import os
import tempfile
import unittest
from unittest.mock import patch

import app as competition


class CompetitionTests(unittest.TestCase):
    def setUp(self):
        self.student = {
            "name": "Test Student",
            "register": "X1",
            "department": "BSC CS",
            "section": "A",
        }
        self.state = competition.new_state(self.student, now=0)

    def test_student_projection_does_not_expose_scores_or_answer_keys(self):
        view = competition.public_view(self.state, now=0)
        self.assertNotIn("score", view)
        self.assertNotIn("mapping", view)
        self.assertNotIn("answer", view["question"])
        self.assertEqual(view["observations"], [])

        competition.update_state(self.state, "toggle", {"index": 0}, now=1)
        competition.update_state(self.state, "wait", {"minutes": 5}, now=2)
        competition.update_state(self.state, "toggle", {"index": 0}, now=3)
        competition.update_state(self.state, "toggle", {"index": 1}, now=4)
        competition.update_state(self.state, "enter", now=5)
        answers = [str(self.state["mapping"].index(i)) for i in range(3)]
        competition.update_state(
            self.state,
            "submit",
            {"connections": answers, "explanation": "Heat and light"},
            now=6,
        )

        self.assertEqual(self.state["score"], 20)
        self.assertNotIn("score", competition.public_view(self.state, now=6))
        self.assertNotIn("answer", competition.public_view(self.state, now=6)["question"])

    def test_questions_expire_and_final_student_view_is_confirmation_only(self):
        competition.expire_state(self.state, now=competition.question_duration())
        for index in range(1, len(competition.QUESTIONS)):
            competition.update_state(
                self.state,
                "submit",
                {
                    "answer": competition.QUESTIONS[index]["answer"],
                    "explanation": "Reason",
                },
                now=competition.question_duration() + index,
            )

        self.assertTrue(self.state["finished"])
        self.assertEqual(self.state["score"], 80)
        self.assertEqual(
            competition.public_view(self.state),
            {"status": "submitted", "count": 5},
        )

    def test_room_can_only_be_entered_once_and_expiry_advances_attempt(self):
        competition.update_state(self.state, "enter", now=1)
        with self.assertRaises(ValueError):
            competition.update_state(self.state, "toggle", {"index": 0}, now=2)
        with self.assertRaises(ValueError):
            competition.update_state(self.state, "enter", now=2)
        competition.expire_state(self.state, now=competition.question_duration() * 5)
        self.assertTrue(self.state["finished"])
        self.assertEqual(self.state["score"], 0)

    def test_registration_rejects_unknown_departments(self):
        invalid = dict(self.student, department="Unknown")
        with self.assertRaises(ValueError):
            competition.validate_student(invalid)
        self.assertEqual(competition.validate_student(self.student)["register"], "X1")

    def test_flask_serves_existing_frontend(self):
        response = competition.app.test_client().get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"CodeFusion 2.0", response.data)

    @patch.dict(os.environ, {
        "ADMIN_PASSWORD": "test-password-only-24-characters-long",
        "SESSION_SECRET": "test-secret-only-32-characters-long",
        "COOKIE_SECURE": "false",
    })
    def test_api_requires_admin_auth_and_keeps_student_status_private(self):
        client = competition.app.test_client()
        with patch.object(competition, "query_database", return_value=[]):
            response = client.get("/api/contest?action=admin_list")
            self.assertEqual(response.status_code, 401)

            response = client.get("/api/contest?action=status")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.get_json(), {"status": "unregistered"})

        response = client.post("/api/contest", json={"action": "event"})
        self.assertEqual(response.status_code, 403)

    def test_start_persists_attempt_in_sqlite_and_sets_student_cookie(self):
        with tempfile.TemporaryDirectory() as directory:
            database_path = os.path.join(directory, "attempts.sqlite")
            with patch.dict(os.environ, {
                "ADMIN_PASSWORD": "test-password-only-24-characters-long",
                "SESSION_SECRET": "test-secret-only-32-characters-long",
                "SQLITE_DATABASE": database_path,
                "COOKIE_SECURE": "false",
            }):
                client = competition.app.test_client()
                response = client.post(
                    "/api/contest",
                    json={"action": "start", "student": self.student},
                    headers={"Origin": "http://localhost"},
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.get_json()["status"], "active")
                self.assertIn("cf_student=", response.headers["Set-Cookie"])

                status = client.get("/api/contest?action=status")
                self.assertEqual(status.status_code, 200)
                self.assertEqual(status.get_json()["status"], "active")


if __name__ == "__main__":
    unittest.main()
