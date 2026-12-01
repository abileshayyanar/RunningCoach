import csv
import io
import zipfile
from datetime import datetime
from defusedxml.ElementTree import iterparse

MAX_XML_BYTES = 2 * 1024 ** 3


def parse_workout_file(file):
    """Returns (runs, skipped). Each run is a dict ready to become a CompletedWorkout."""
    name = (file.filename or "").lower()
    if name.endswith(".zip"):
        return parse_zip(file.stream)
    if name.endswith(".xml"):
        return parse_apple_health(file.stream)
    if name.endswith(".csv"):
        return parse_csv(file.stream.read())
    raise ValueError("Upload an Apple Health export (.zip or .xml) or a .csv file")


def parse_zip(stream):
    with zipfile.ZipFile(stream) as zf:
        member = None
        for info in zf.infolist():
            if info.filename.endswith("export.xml"):
                member = info
        if member is None:
            raise ValueError("No export.xml found inside that zip file")
        if member.file_size > MAX_XML_BYTES:
            raise ValueError("That export is too large to import")
        with zf.open(member) as xml_file:
            return parse_apple_health(xml_file)


def to_float(text):
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def to_seconds(value, unit):
    number = to_float(value)
    if number is None:
        return None
    if unit == "sec" or unit == "s":
        return number
    if unit == "hr" or unit == "h":
        return number * 3600
    return number * 60  # Apple Health's default is minutes


def to_miles(value, unit):
    number = to_float(value)
    if number is None:
        return None
    if unit == "km":
        return number * 0.621371
    if unit == "m":
        return number / 1609.344
    return number  # "mi"


def parse_apple_health(stream):
    runs = []
    skipped = 0
    root = None

    for event, elem in iterparse(stream, events=("start", "end")):
        if event == "start":
            if root is None:
                root = elem
            continue

        if elem.tag == "Workout":
            if elem.get("workoutActivityType") != "HKWorkoutActivityTypeRunning":
                skipped += 1
            else:
                run = apple_workout_to_run(elem)
                if run is None:
                    skipped += 1
                else:
                    runs.append(run)

        # Drop finished top-level records so a huge export doesn't fill memory
        if elem.tag in ("Record", "Workout", "ActivitySummary", "Correlation"):
            root.clear()

    return runs, skipped


def apple_workout_to_run(elem):
    seconds = to_seconds(elem.get("duration"), elem.get("durationUnit"))
    miles = to_miles(elem.get("totalDistance"), elem.get("totalDistanceUnit"))

    # Newer iOS versions store distance in a child statistics element instead
    if miles is None:
        for stat in elem.findall("WorkoutStatistics"):
            if stat.get("type") == "HKQuantityTypeIdentifierDistanceWalkingRunning":
                miles = to_miles(stat.get("sum"), stat.get("unit"))

    start = elem.get("startDate") or ""
    try:
        day = datetime.strptime(start[:10], "%Y-%m-%d").date()
    except ValueError:
        return None
    if seconds is None or miles is None or seconds <= 0 or miles <= 0:
        return None

    return {
        "external_id": f"apple:{start}:{round(seconds)}",
        "workout_date": day,
        "source": "apple_health",
        "distance_miles": round(miles, 2),
        "duration_seconds": round(seconds),
    }


def parse_clock(text):
    """'32:10' or '1:05:30' -> seconds, or a plain number of seconds. None if invalid."""
    text = text.strip()
    if ":" not in text:
        return to_float(text)
    total = 0
    for part in text.split(":"):
        number = to_float(part)
        if number is None:
            return None
        total = total * 60 + number
    return total


def parse_csv(raw):
    text = raw.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None:
        raise ValueError("That CSV file is empty")
    headers = [h.strip().lower() for h in reader.fieldnames]

    has_distance = "distance_miles" in headers or "distance_km" in headers
    has_time = "duration" in headers or "duration_seconds" in headers
    if "date" not in headers or not has_distance or not has_time:
        raise ValueError(
            "CSV needs the columns: date, distance_miles (or distance_km), "
            "and duration (like 32:10) or duration_seconds"
        )

    runs = []
    skipped = 0
    for row in reader:
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
        try:
            day = datetime.strptime(row["date"][:10], "%Y-%m-%d").date()
        except ValueError:
            skipped += 1
            continue

        if "distance_miles" in row and row["distance_miles"] != "":
            miles = to_float(row["distance_miles"])
        else:
            km = to_float(row.get("distance_km"))
            miles = None if km is None else km * 0.621371

        if row.get("duration_seconds"):
            seconds = to_float(row["duration_seconds"])
        else:
            seconds = parse_clock(row.get("duration", ""))

        if seconds is None or miles is None or seconds <= 0 or miles <= 0:
            skipped += 1
            continue

        runs.append({
            "external_id": f"csv:{day}:{miles:.2f}:{round(seconds)}",
            "workout_date": day,
            "source": "csv",
            "distance_miles": round(miles, 2),
            "duration_seconds": round(seconds),
        })
    return runs, skipped
