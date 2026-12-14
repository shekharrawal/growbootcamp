def test_find_users(db):
    db.execute(
        "SELECT * FROM users WHERE name = %s AND email LIKE %s",
        ("test", "shekharrawal96+%@gmail.com"),
    )
    users = db.fetchall()
    print(users)
    assert users