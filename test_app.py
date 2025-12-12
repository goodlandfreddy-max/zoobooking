import unittest
import os
import sqlite3
from app import app, init_db


# Helper: always open DB fresh
def get_test_db():
    return sqlite3.connect(app.config["DATABASE"])


class FlaskAppTestCase(unittest.TestCase):

    def setUp(self):
        app.config["TESTING"] = True
        app.config["DATABASE"] = "test.db"
        app.config["SECRET_KEY"] = "test"

        # Ensure DB not in use
        if os.path.exists("test.db"):
            os.remove("test.db")

        init_db()  # create schema

        self.client = app.test_client()

        # Log in default test user
        db = get_test_db()
        c = db.cursor()
        c.execute("INSERT INTO users (username, password) VALUES ('test', 'pass')")
        db.commit()
        db.close()

        with self.client.session_transaction() as sess:
            sess["user_id"] = 1

    # ────────────────────────────
    # EDUCATION PAGE LOADS
    # ────────────────────────────
    def test_education_page_loads(self):
        r = self.client.get("/education")
        self.assertEqual(r.status_code, 200)

    # ────────────────────────────
    # USER SAVED
    # ────────────────────────────
    def test_user_saved_in_database(self):
        self.client.post(
            "/register",
            data={"username": "Bob", "password": "123456"},
            follow_redirects=True
        )

        conn = get_test_db()
        c = conn.cursor()
        c.execute("SELECT username FROM users WHERE username='Bob'")
        result = c.fetchone()
        conn.close()

        self.assertIsNotNone(result)

    # ────────────────────────────
    # BOOKING SAVED
    # ────────────────────────────
    def test_booking_is_saved(self):
        self.client.post(
            "/booking",
            data={
                "date": "2025-12-12",
                "adults": 2,
                "children": 1,
                "students": 0,
                "carer": 0,
                "concession": 0,
                "under3": 0,
                "guidebook": 1
            },
            follow_redirects=True
        )

        conn = get_test_db()
        c = conn.cursor()
        c.execute("SELECT COUNT(*) FROM bookings")
        count = c.fetchone()[0]
        conn.close()

        self.assertGreater(count, 0)

    def tearDown(self):
        if os.path.exists("test.db"):
            os.remove("test.db")


if __name__ == "__main__":
    unittest.main()
