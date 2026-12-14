import os

import pymysql
import pytest
from dotenv import load_dotenv

load_dotenv()

EMAIL = "shekharrawal96+1797157885@gmail.com"  # the only user to delete
DRY_RUN = False  # True = preview only, False = really delete

# if the user created or graded any of these, stop
CONTENT = [
    ("announcements", "user_id"),
    ("assignments", "created_by"),
    ("grades", "graded_by"),
    ("lessons", "created_by"),
    ("questions", "created_by"),
    ("quizzes", "created_by"),
]

# the user's own data, deleted before the user
DELETES = [
    "DELETE FROM attendance_correction_requests WHERE user_id = %s",
    "DELETE FROM attendance_records WHERE user_id = %s",
    "DELETE FROM quiz_attempts WHERE user_id = %s",
    "DELETE FROM submissions WHERE user_id = %s",
    "DELETE FROM tickets WHERE requester_id = %s",
    "DELETE FROM ticket_messages WHERE user_id = %s",
    "DELETE FROM enrollments WHERE user_id = %s",
]


def test_delete_user():
    # autocommit is off by default: nothing is saved until commit()
    conn = pymysql.connect(
        host=os.environ["DB_HOST"],
        port=int(os.getenv("DB_PORT", "3306")),
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        database=os.environ["DB_NAME"],
        cursorclass=pymysql.cursors.DictCursor,
    )

    try:
        with conn.cursor() as db:
            # 1. find exactly this user
            db.execute("SELECT id, name, email FROM users WHERE email = %s", (EMAIL,))
            users = db.fetchall()
            if not users:
                pytest.skip(f"No user found with email {EMAIL}")
            assert len(users) == 1, f"Expected 1 user, found {len(users)}"
            user_id = users[0]["id"]
            print("\nUser:", users[0])

            # 2. stop if the user created or graded content
            for table, column in CONTENT:
                db.execute(f"SELECT COUNT(*) AS total FROM {table} WHERE {column} = %s", (user_id,))
                row = db.fetchone()
                assert row is not None and row["total"] == 0, f"Stopped: user has rows in {table}"

            # 3. delete the user's own data
            for query in DELETES:
                count = db.execute(query, (user_id,))
                print(count, "row(s):", query)

            # 4. delete the user
            count = db.execute("DELETE FROM users WHERE id = %s", (user_id,))
            assert count == 1, f"Expected to delete 1 user, got {count}"
            print(count, "user row")

        # 5. save or undo
        if DRY_RUN:
            conn.rollback()
            print("DRY RUN: nothing was deleted")
        else:
            conn.commit()
            print("User deleted")
    finally:
        conn.close()  # anything not committed is undone