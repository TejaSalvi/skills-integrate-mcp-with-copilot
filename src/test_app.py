import json
import os
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import app


class TeacherAccessTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.teachers_file = Path(self.temp_dir.name) / "teachers.json"
        self.teachers_file.write_text(
            json.dumps({"teachers": {"coach": app.hash_password("correct horse")}}),
            encoding="utf-8",
        )
        self.env_patch = patch.dict(
            os.environ,
            {
                "SESSION_SECRET": "test-session-secret-with-at-least-32-bytes",
                "SESSION_COOKIE_SECURE": "false",
            },
        )
        self.env_patch.start()
        self.teachers_file_patch = patch.object(app, "TEACHERS_FILE", self.teachers_file)
        self.teachers_file_patch.start()
        self.original_activities = app.activities
        app.activities = deepcopy(app.activities)
        self.client = TestClient(app.app)

    def tearDown(self):
        self.client.close()
        app.activities = self.original_activities
        self.teachers_file_patch.stop()
        self.env_patch.stop()
        self.temp_dir.cleanup()

    def test_activity_view_is_public_but_membership_changes_require_teacher(self):
        activity = "Chess Club"
        original_participants = list(app.activities[activity]["participants"])

        response = self.client.get("/activities")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()[activity]["participants"], original_participants)

        signup_response = self.client.post(
            f"/activities/{activity}/signup",
            params={"email": "student@mergington.edu"},
            headers={"Origin": "http://testserver"},
        )
        unregister_response = self.client.delete(
            f"/activities/{activity}/unregister",
            params={"email": original_participants[0]},
            headers={"Origin": "http://testserver"},
        )

        self.assertEqual(signup_response.status_code, 401)
        self.assertEqual(unregister_response.status_code, 401)
        self.assertEqual(app.activities[activity]["participants"], original_participants)

    def test_teacher_login_and_csrf_protect_membership_changes(self):
        login_response = self.client.post(
            "/auth/login",
            json={"username": "coach", "password": "correct horse"},
            headers={"Origin": "http://testserver"},
        )
        self.assertEqual(login_response.status_code, 200)
        self.assertEqual(login_response.headers["cache-control"], "no-store")
        csrf_token = login_response.json()["csrf_token"]

        missing_csrf_response = self.client.post(
            "/activities/Chess%20Club/signup",
            params={"email": "student@mergington.edu"},
            headers={"Origin": "http://testserver"},
        )
        self.assertEqual(missing_csrf_response.status_code, 403)

        signup_response = self.client.post(
            "/activities/Chess%20Club/signup",
            params={"email": "student@mergington.edu"},
            headers={
                "Origin": "http://testserver",
                "X-CSRF-Token": csrf_token,
            },
        )
        self.assertEqual(signup_response.status_code, 200)
        self.assertIn(
            "student@mergington.edu",
            app.activities["Chess Club"]["participants"],
        )

        unregister_response = self.client.delete(
            "/activities/Chess%20Club/unregister",
            params={"email": "student@mergington.edu"},
            headers={
                "Origin": "http://testserver",
                "X-CSRF-Token": csrf_token,
            },
        )
        self.assertEqual(unregister_response.status_code, 200)
        self.assertNotIn(
            "student@mergington.edu",
            app.activities["Chess Club"]["participants"],
        )

        logout_response = self.client.post(
            "/auth/logout",
            headers={
                "Origin": "http://testserver",
                "X-CSRF-Token": csrf_token,
            },
        )
        self.assertEqual(logout_response.status_code, 200)
        session_response = self.client.get("/auth/session")
        self.assertEqual(session_response.json(), {"authenticated": False})
        self.assertEqual(session_response.headers["cache-control"], "no-store")

    def test_invalid_password_and_cross_origin_login_are_rejected(self):
        wrong_password = self.client.post(
            "/auth/login",
            json={"username": "coach", "password": "incorrect"},
            headers={"Origin": "http://testserver"},
        )
        cross_origin = self.client.post(
            "/auth/login",
            json={"username": "coach", "password": "correct horse"},
            headers={"Origin": "https://attacker.example"},
        )

        self.assertEqual(wrong_password.status_code, 401)
        self.assertEqual(cross_origin.status_code, 403)


if __name__ == "__main__":
    unittest.main()
