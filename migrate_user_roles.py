from sqlalchemy import inspect, text

from app import create_app
from app.extensions import db


app = create_app()

with app.app_context():

    inspector = inspect(db.engine)

    columns = [
        column["name"]
        for column in inspector.get_columns("user")
    ]

    if "role" not in columns:
        with db.engine.begin() as connection:
            connection.execute(
                text(
                    "ALTER TABLE user "
                    "ADD COLUMN role VARCHAR(20) "
                    "NOT NULL DEFAULT 'customer'"
                )
            )

        print("SUCCESS: User role column added.")

    else:
        print("INFO: User role column already exists.")

    email = input(
        "\nEnter the email address of the account "
        "to promote to administrator: "
    ).strip().lower()

    with db.engine.begin() as connection:

        result = connection.execute(
            text(
                "UPDATE user SET role = 'admin' "
                "WHERE lower(email) = :email"
            ),
            {"email": email}
        )

        if result.rowcount == 1:
            print("\nSUCCESS: Account promoted to administrator.")

        else:
            print("\nERROR: No matching account found.")
            print("No account was promoted.")

    with db.engine.connect() as connection:
        accounts = connection.execute(
            text(
                "SELECT username, email, role "
                "FROM user ORDER BY id"
            )
        ).fetchall()

        print("\nCURRENT USER ACCOUNTS")
        print("=" * 60)

        for account in accounts:
            print(
                f"Username: {account.username} | "
                f"Email: {account.email} | "
                f"Role: {account.role}"
            )