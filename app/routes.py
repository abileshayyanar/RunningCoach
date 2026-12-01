import zipfile
from datetime import date, timedelta
from xml.etree.ElementTree import ParseError
from flask import Blueprint, g, jsonify, render_template, request
from app import db
from app.auth import login_required
from app.models import RunningProfile, CompletedWorkout, TrainingPlan, PlannedWorkout
from app.training_plan import generate_plan, default_weeks, RACE_NAMES
from app.workout_import import parse_workout_file

bp = Blueprint("main", __name__)


def my_profile():
    return RunningProfile.query.filter_by(user_id=g.user.id).first()


def my_plan():
    return TrainingPlan.query.filter_by(user_id=g.user.id, is_active=True).first()


@bp.get("/")
def index():
    return render_template("index.html")


@bp.get("/api/health")
def health():
    return jsonify({"status": "ok", "date": date.today().isoformat()})


@bp.get("/api/profile")
@login_required
def get_profile():
    return jsonify(profile_to_dict(my_profile()))


@bp.put("/api/profile")
@login_required
def update_profile():
    p = my_profile()
    data = request.get_json(silent=True) or {}
    allowed = {
        "current_5k_seconds", "goal_5k_seconds", "goal_type",
        "weekly_mileage_min", "weekly_mileage_max", "longest_run_miles",
        "runs_per_week_min", "runs_per_week_max",
    }
    numbers = [
        "current_5k_seconds", "weekly_mileage_min", "weekly_mileage_max",
        "longest_run_miles", "runs_per_week_min", "runs_per_week_max",
    ]
    for key in numbers:
        if key in data:
            if not isinstance(data[key], (int, float)) or data[key] <= 0:
                return jsonify({"error": f"{key} must be a positive number"}), 400

    low = data.get("weekly_mileage_min", p.weekly_mileage_min)
    high = data.get("weekly_mileage_max", p.weekly_mileage_max)
    if low is not None and high is not None and low > high:
        return jsonify({"error": "Weekly mileage min can't be above max"}), 400
    low = data.get("runs_per_week_min", p.runs_per_week_min)
    high = data.get("runs_per_week_max", p.runs_per_week_max)
    if low > high:
        return jsonify({"error": "Runs per week min can't be above max"}), 400

    for key in allowed:
        if key in data:
            setattr(p, key, data[key])
    db.session.commit()
    return jsonify(profile_to_dict(p))


@bp.post("/api/plan")
@login_required
def create_plan():
    data = request.get_json(silent=True) or {}
    distance = data.get("distance", "5k")
    if distance not in RACE_NAMES:
        return jsonify({"error": "Unknown distance"}), 400

    p = my_profile()
    if not profile_is_complete(p):
        return jsonify({"error": "Finish your running profile first"}), 400

    runs = int(data.get("runs_per_week", p.runs_per_week_max))
    weeks = int(data.get("weeks", default_weeks(distance)))

    # Plans start on the Monday of the current week
    today = date.today()
    start = today - timedelta(days=today.weekday())

    # Only one active plan at a time
    for old in TrainingPlan.query.filter_by(user_id=g.user.id, is_active=True).all():
        old.is_active = False

    plan = TrainingPlan(
        user_id=g.user.id,
        name=f"{RACE_NAMES[distance]} plan",
        start_date=start,
        duration_weeks=weeks,
        is_active=True,
    )
    db.session.add(plan)
    db.session.flush()

    mileage = (p.weekly_mileage_min + p.weekly_mileage_max) / 2
    workouts = generate_plan(
        distance, start, runs, weeks,
        p.current_5k_seconds, mileage, p.longest_run_miles,
    )
    for w in workouts:
        db.session.add(PlannedWorkout(plan_id=plan.id, **w))

    p.goal_type = distance
    db.session.commit()
    return jsonify(plan_to_dict(plan))


@bp.get("/api/plan")
@login_required
def get_plan():
    plan = my_plan()
    if plan is None:
        return jsonify(None)
    return jsonify(plan_to_dict(plan))


@bp.delete("/api/plan")
@login_required
def delete_plan():
    plan = my_plan()
    if plan is not None:
        plan.is_active = False
        db.session.commit()
    return jsonify({"ok": True})


@bp.get("/api/week")
@login_required
def get_week():
    plan = my_plan()
    if plan is None:
        return jsonify({"plan": None, "workouts": []})

    today = date.today()
    monday = today - timedelta(days=today.weekday())
    sunday = monday + timedelta(days=6)

    planned = PlannedWorkout.query.filter(
        PlannedWorkout.plan_id == plan.id,
        PlannedWorkout.workout_date >= monday,
        PlannedWorkout.workout_date <= sunday,
    ).order_by(PlannedWorkout.workout_date).all()

    result = []
    for w in planned:
        item = planned_to_dict(w)
        done = CompletedWorkout.query.filter_by(planned_workout_id=w.id).first()
        if done is not None:
            item["result"] = {
                "distance_miles": done.distance_miles,
                "duration_seconds": done.duration_seconds,
                "pace_seconds_per_mile": done.average_pace_seconds_per_mile,
            }
        result.append(item)

    week_number = result[0]["week_number"] if result else None
    return jsonify({
        "plan": plan_to_dict(plan),
        "week_number": week_number,
        "workouts": result,
    })


@bp.post("/api/workouts/<int:workout_id>/complete")
@login_required
def complete_workout(workout_id):
    w = db.session.get(PlannedWorkout, workout_id)
    plan = db.session.get(TrainingPlan, w.plan_id) if w is not None else None
    if plan is None or plan.user_id != g.user.id:
        return jsonify({"error": "Workout not found"}), 404

    data = request.get_json(silent=True) or {}
    seconds = int(data.get("duration_seconds", 0))
    miles = float(data.get("distance_miles", w.target_distance_miles or 0))
    if seconds <= 0 or miles <= 0:
        return jsonify({"error": "Time and distance must be greater than zero"}), 400

    done = CompletedWorkout.query.filter_by(planned_workout_id=w.id).first()
    if done is None:
        done = CompletedWorkout(planned_workout_id=w.id, user_id=g.user.id)
        db.session.add(done)
    done.workout_date = date.today()
    done.source = "timer"
    done.distance_miles = miles
    done.duration_seconds = seconds
    done.average_pace_seconds_per_mile = int(seconds / miles)
    w.completed = True
    db.session.commit()
    return jsonify({"ok": True})


@bp.get("/api/workouts/recent")
@login_required
def recent_workouts():
    limit = min(request.args.get("limit", 10, type=int), 100)
    offset = request.args.get("offset", 0, type=int)
    workouts = CompletedWorkout.query.filter_by(user_id=g.user.id).order_by(
        CompletedWorkout.workout_date.desc(), CompletedWorkout.id.desc()
    ).offset(offset).limit(limit).all()
    return jsonify([{
        "id": w.id,
        "date": w.workout_date.isoformat(),
        "distance_miles": w.distance_miles,
        "duration_seconds": w.duration_seconds,
        "pace_seconds_per_mile": w.average_pace_seconds_per_mile,
        "source": w.source,
    } for w in workouts])


@bp.post("/api/import")
@login_required
def import_workouts():
    file = request.files.get("file")
    if file is None or file.filename == "":
        return jsonify({"error": "Choose a file first"}), 400

    try:
        runs, skipped = parse_workout_file(file)
    except (ValueError, ParseError, zipfile.BadZipFile) as error:
        message = str(error) if isinstance(error, ValueError) else "Couldn't read that file"
        return jsonify({"error": message}), 400

    # Skip runs this user already imported, including repeats inside the file
    rows = db.session.query(CompletedWorkout.external_id).filter(
        CompletedWorkout.user_id == g.user.id,
        CompletedWorkout.external_id.isnot(None),
    ).all()
    seen = {row[0] for row in rows}

    imported = 0
    duplicates = 0
    for run in runs:
        if run["external_id"] in seen:
            duplicates += 1
            continue
        seen.add(run["external_id"])
        db.session.add(CompletedWorkout(
            user_id=g.user.id,
            workout_date=run["workout_date"],
            source=run["source"],
            distance_miles=run["distance_miles"],
            duration_seconds=run["duration_seconds"],
            average_pace_seconds_per_mile=int(run["duration_seconds"] / run["distance_miles"]),
            external_id=run["external_id"],
        ))
        imported += 1
    db.session.commit()
    return jsonify({"imported": imported, "duplicates": duplicates, "skipped": skipped})


def plan_to_dict(plan):
    return {
        "id": plan.id,
        "name": plan.name,
        "start_date": plan.start_date.isoformat(),
        "duration_weeks": plan.duration_weeks,
    }


def planned_to_dict(w):
    return {
        "id": w.id,
        "date": w.workout_date.isoformat(),
        "week_number": w.week_number,
        "type": w.workout_type,
        "title": w.title,
        "description": w.description,
        "distance_miles": w.target_distance_miles,
        "duration_minutes": w.target_duration_minutes,
        "completed": w.completed,
    }


def profile_is_complete(p):
    return (p.current_5k_seconds is not None and p.weekly_mileage_min is not None
            and p.weekly_mileage_max is not None and p.longest_run_miles is not None)


def profile_to_dict(p):
    return {
        "complete": profile_is_complete(p),
        "current_5k_seconds": p.current_5k_seconds,
        "goal_5k_seconds": p.goal_5k_seconds,
        "goal_type": p.goal_type,
        "weekly_mileage_min": p.weekly_mileage_min,
        "weekly_mileage_max": p.weekly_mileage_max,
        "longest_run_miles": p.longest_run_miles,
        "runs_per_week_min": p.runs_per_week_min,
        "runs_per_week_max": p.runs_per_week_max,
    }
