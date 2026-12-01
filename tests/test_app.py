import io
import unittest
import zipfile
from app import create_app

APPLE_XML = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE HealthData [
<!ELEMENT HealthData (ExportDate,Me,(Record|Workout)*)>
<!ATTLIST HealthData locale CDATA #REQUIRED>
<!ELEMENT Workout (WorkoutStatistics*)>
<!ATTLIST Workout workoutActivityType CDATA #REQUIRED>
]>
<HealthData locale="en_US">
 <ExportDate value="2026-11-30 08:00:00 -0700"/>
 <Record type="HKQuantityTypeIdentifierStepCount" value="100" startDate="2026-01-01 08:00:00 -0700"/>
 <Workout workoutActivityType="HKWorkoutActivityTypeRunning" duration="30" durationUnit="min" totalDistance="3.1" totalDistanceUnit="mi" startDate="2026-05-01 07:15:00 -0600"/>
 <Workout workoutActivityType="HKWorkoutActivityTypeRunning" duration="25" durationUnit="min" startDate="2026-05-03 07:00:00 -0600">
  <WorkoutStatistics type="HKQuantityTypeIdentifierDistanceWalkingRunning" sum="5" unit="km"/>
 </Workout>
 <Workout workoutActivityType="HKWorkoutActivityTypeCycling" duration="60" durationUnit="min" totalDistance="12" totalDistanceUnit="mi" startDate="2026-05-04 07:00:00 -0600"/>
</HealthData>
"""

PROFILE = {
    "current_5k_seconds": 1800, "weekly_mileage_min": 15, "weekly_mileage_max": 20,
    "longest_run_miles": 5, "runs_per_week_min": 4, "runs_per_week_max": 5,
}


def make_app():
    return create_app({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "SECRET_KEY": "test",
    })


class BaseTest(unittest.TestCase):
    def setUp(self):
        self.app = make_app()
        self.client = self.app.test_client()

    def register(self, client, email="a@example.com"):
        return client.post("/api/register", json={"email": email, "password": "password123", "name": "A"})


class AuthTest(BaseTest):
    def test_home_page_and_health(self):
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.get("/api/health").json["status"], "ok")

    def test_api_needs_login(self):
        self.assertEqual(self.client.get("/api/profile").status_code, 401)
        self.assertEqual(self.client.get("/api/week").status_code, 401)

    def test_register_login_logout(self):
        self.assertEqual(self.register(self.client).status_code, 200)
        self.assertEqual(self.client.get("/api/me").json["email"], "a@example.com")
        self.client.post("/api/logout")
        self.assertEqual(self.client.get("/api/me").status_code, 401)
        bad = self.client.post("/api/login", json={"email": "a@example.com", "password": "wrong"})
        self.assertEqual(bad.status_code, 401)
        good = self.client.post("/api/login", json={"email": "a@example.com", "password": "password123"})
        self.assertEqual(good.status_code, 200)

    def test_register_rules(self):
        self.register(self.client)
        self.assertEqual(self.register(self.app.test_client()).status_code, 400)  # duplicate
        short = self.client.post("/api/register", json={"email": "b@example.com", "password": "short"})
        self.assertEqual(short.status_code, 400)


class DataTest(BaseTest):
    def test_new_profile_is_empty_and_plan_blocked(self):
        self.register(self.client)
        profile = self.client.get("/api/profile").json
        self.assertFalse(profile["complete"])
        self.assertEqual(self.client.post("/api/plan", json={"distance": "5k"}).status_code, 400)

    def test_profile_validation_and_plan(self):
        self.register(self.client)
        self.assertEqual(self.client.put("/api/profile", json={"weekly_mileage_min": 30, "weekly_mileage_max": 20}).status_code, 400)
        self.assertEqual(self.client.put("/api/profile", json={"current_5k_seconds": -1}).status_code, 400)
        self.assertTrue(self.client.put("/api/profile", json=PROFILE).json["complete"])
        plan = self.client.post("/api/plan", json={"distance": "10k", "runs_per_week": 4})
        self.assertEqual(plan.status_code, 200)
        week = self.client.get("/api/week").json
        self.assertEqual(len(week["workouts"]) > 0, True)

    def test_users_are_separate(self):
        self.register(self.client, "a@example.com")
        self.client.put("/api/profile", json=PROFILE)
        self.client.post("/api/plan", json={"distance": "5k"})
        workout_id = self.client.get("/api/week").json["workouts"][0]["id"]
        self.client.post(f"/api/workouts/{workout_id}/complete", json={"duration_seconds": 1500, "distance_miles": 3})

        other = self.app.test_client()
        self.register(other, "b@example.com")
        self.assertIsNone(other.get("/api/plan").json)
        self.assertEqual(other.get("/api/workouts/recent").json, [])
        self.assertIsNone(other.get("/api/profile").json["current_5k_seconds"])
        stolen = other.post(f"/api/workouts/{workout_id}/complete", json={"duration_seconds": 100, "distance_miles": 1})
        self.assertEqual(stolen.status_code, 404)
        self.assertEqual(len(self.client.get("/api/workouts/recent").json), 1)


class ImportTest(BaseTest):
    def upload(self, client, name, data):
        return client.post("/api/import", data={"file": (io.BytesIO(data), name)},
                           content_type="multipart/form-data")

    def test_apple_health_xml_and_zip(self):
        self.register(self.client)
        result = self.upload(self.client, "export.xml", APPLE_XML.encode()).json
        self.assertEqual(result, {"imported": 2, "duplicates": 0, "skipped": 1})
        runs = self.client.get("/api/workouts/recent").json
        self.assertEqual(len(runs), 2)
        self.assertEqual(runs[0]["date"], "2026-05-03")
        self.assertAlmostEqual(runs[0]["distance_miles"], 3.11, places=2)  # 5 km
        # Same data again as a zip: nothing new
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as zf:
            zf.writestr("apple_health_export/export.xml", APPLE_XML)
        again = self.upload(self.client, "export.zip", buffer.getvalue()).json
        self.assertEqual(again["imported"], 0)
        self.assertEqual(again["duplicates"], 2)

    def test_csv(self):
        self.register(self.client)
        csv_text = "Date,Distance_KM,Duration\n2026-06-01,10,50:00\n2026-06-03,5,0:24:30\nbad,1,1\n"
        result = self.upload(self.client, "runs.csv", csv_text.encode()).json
        self.assertEqual(result["imported"], 2)
        self.assertEqual(result["skipped"], 1)
        missing = self.upload(self.client, "runs.csv", b"foo,bar\n1,2\n")
        self.assertEqual(missing.status_code, 400)

    def test_bad_files(self):
        self.register(self.client)
        self.assertEqual(self.upload(self.client, "notes.txt", b"hi").status_code, 400)
        self.assertEqual(self.upload(self.client, "export.zip", b"not a zip").status_code, 400)
        self.assertEqual(self.upload(self.client, "export.xml", b"<broken").status_code, 400)


if __name__ == "__main__":
    unittest.main()
