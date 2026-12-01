from datetime import datetime, date
from app import db

class User(db.Model):
    __tablename__ = "app_user"
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    name = db.Column(db.String(60), nullable=True)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class RunningProfile(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("app_user.id"), nullable=False, unique=True)
    current_5k_seconds = db.Column(db.Integer, nullable=True)
    goal_5k_seconds = db.Column(db.Integer, nullable=True)
    goal_type = db.Column(db.String(40), nullable=False, default="general_improvement")
    weekly_mileage_min = db.Column(db.Float, nullable=True)
    weekly_mileage_max = db.Column(db.Float, nullable=True)
    longest_run_miles = db.Column(db.Float, nullable=True)
    runs_per_week_min = db.Column(db.Integer, nullable=False, default=4)
    runs_per_week_max = db.Column(db.Integer, nullable=False, default=5)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class TrainingPlan(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("app_user.id"), nullable=False)
    name = db.Column(db.String(120), nullable=False)
    start_date = db.Column(db.Date, nullable=False)
    duration_weeks = db.Column(db.Integer, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class PlannedWorkout(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    plan_id = db.Column(db.Integer, db.ForeignKey("training_plan.id"), nullable=False)
    workout_date = db.Column(db.Date, nullable=False)
    week_number = db.Column(db.Integer, nullable=False)
    workout_type = db.Column(db.String(30), nullable=False)
    title = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text, nullable=True)
    target_distance_miles = db.Column(db.Float, nullable=True)
    target_duration_minutes = db.Column(db.Float, nullable=True)
    completed = db.Column(db.Boolean, default=False, nullable=False)

class CompletedWorkout(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("app_user.id"), nullable=False)
    planned_workout_id = db.Column(db.Integer, db.ForeignKey("planned_workout.id"), nullable=True)
    workout_date = db.Column(db.Date, nullable=False, default=date.today)
    source = db.Column(db.String(20), nullable=False, default="manual")
    distance_miles = db.Column(db.Float, nullable=False)
    duration_seconds = db.Column(db.Integer, nullable=False)
    average_pace_seconds_per_mile = db.Column(db.Integer, nullable=True)
    perceived_effort = db.Column(db.Integer, nullable=True)
    notes = db.Column(db.Text, nullable=True)
    external_id = db.Column(db.String(120), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
