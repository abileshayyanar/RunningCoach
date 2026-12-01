from datetime import timedelta

# Race distance in miles
RACE_MILES = {"5k": 3.11, "10k": 6.21, "half": 13.11, "marathon": 26.22}
RACE_NAMES = {"5k": "5K", "10k": "10K", "half": "Half Marathon", "marathon": "Marathon"}


def default_weeks(distance):
    if distance == "5k":
        return 8
    if distance == "10k":
        return 10
    if distance == "half":
        return 12
    return 16


def peak_long_run(distance):
    if distance == "5k":
        return 7.0
    if distance == "10k":
        return 9.0
    if distance == "half":
        return 12.0
    return 20.0


def peak_weekly_miles(distance):
    if distance == "5k":
        return 25.0
    if distance == "10k":
        return 30.0
    if distance == "half":
        return 35.0
    return 45.0


def format_pace(seconds_per_mile):
    s = int(round(seconds_per_mile))
    return f"{s // 60}:{s % 60:02d}/mi"


def run_days(runs_per_week):
    """Weekday numbers (Mon=0) as [easy/quality/long layout]. Returns list of (weekday, kind)."""
    if runs_per_week <= 3:
        return [(1, "easy"), (3, "quality"), (5, "long")]
    if runs_per_week == 4:
        return [(1, "easy"), (2, "quality"), (4, "easy"), (6, "long")]
    return [(0, "easy"), (1, "quality"), (3, "easy"), (4, "easy"), (6, "long")]


def quality_description(week, distance, pace5k, tempo_pace):
    if week % 2 == 1:
        return (f"Tempo: 1 mi easy warm-up, 15-25 min at {format_pace(tempo_pace)} "
                f"(comfortably hard), 1 mi easy cool-down.")
    if distance == "5k" or distance == "10k":
        return (f"Intervals: 1 mi warm-up, 5-6 x 800m at {format_pace(pace5k)} "
                f"with 90 sec jog between, 1 mi cool-down.")
    return (f"Steady: 1 mi warm-up, 3-4 mi at {format_pace(tempo_pace + 15)}, "
            f"1 mi cool-down.")


def generate_plan(distance, start_date, runs_per_week, weeks,
                  current_5k_seconds, weekly_miles, longest_run):
    """Returns a list of workout dicts. start_date should be a Monday."""
    if runs_per_week < 3:
        runs_per_week = 3
    if runs_per_week > 5:
        runs_per_week = 5

    pace5k = (current_5k_seconds or 33 * 60) / 3.107
    easy_pace = pace5k + 90
    tempo_pace = pace5k + 25

    race_miles = RACE_MILES[distance]
    peak_long = peak_long_run(distance)
    peak_total = peak_weekly_miles(distance)
    taper_weeks = 1
    if distance == "half" or distance == "marathon":
        taper_weeks = 2
    build_weeks = weeks - taper_weeks

    layout = run_days(runs_per_week)
    workouts = []

    for week in range(1, weeks + 1):
        # How far through the build phase we are (0 to 1)
        if week <= build_weeks:
            progress = (week - 1) / max(build_weeks - 1, 1)
        else:
            progress = 1.0

        long_miles = longest_run + (peak_long - longest_run) * progress
        total_miles = weekly_miles + (peak_total - weekly_miles) * progress

        if week <= build_weeks:
            # Every 4th week is a lighter recovery week
            if week % 4 == 0 and week < build_weeks:
                long_miles = long_miles * 0.75
                total_miles = total_miles * 0.8
        else:
            long_miles = long_miles * 0.6
            total_miles = total_miles * 0.65

        other_runs = runs_per_week - 1
        other_miles = (total_miles - long_miles) / other_runs
        if other_miles < 2:
            other_miles = 2.0

        for weekday, kind in layout:
            day = start_date + timedelta(days=(week - 1) * 7 + weekday)
            if kind == "long":
                miles = long_miles
                title = "Long run"
                desc = f"Easy, conversational effort around {format_pace(easy_pace + 15)}."
                wtype = "long"
            elif kind == "quality":
                miles = other_miles
                title = "Tempo run" if week % 2 == 1 else "Speed session"
                desc = quality_description(week, distance, pace5k, tempo_pace)
                wtype = "quality"
            else:
                miles = other_miles
                title = "Easy run"
                desc = f"Relaxed effort around {format_pace(easy_pace)}."
                wtype = "easy"

            # Final week: the long run slot becomes race day
            if week == weeks and kind == "long":
                miles = race_miles
                title = f"Race day: {RACE_NAMES[distance]}"
                desc = "Start controlled, finish strong. Trust your training."
                wtype = "race"

            if wtype != "race":
                miles = round(miles * 2) / 2 if miles >= 3 else round(miles, 1)
            else:
                miles = round(miles, 1)
            workouts.append({
                "workout_date": day,
                "week_number": week,
                "workout_type": wtype,
                "title": title,
                "description": desc,
                "target_distance_miles": miles,
                "target_duration_minutes": round(miles * easy_pace / 60),
            })

    return workouts
