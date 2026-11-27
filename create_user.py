
from werkzeug.security import generate_password_hash
from db import get_connection

username = input("Create username: ").strip()
password = input("Create password: ")

if not username or not password:
    print("Username and password are required.")
    raise SystemExit(1)

password_hash = generate_password_hash(password)

connection = get_connection()

if connection is None:
    print("Database connection failed.")
    raise SystemExit(1)

cursor = connection.cursor()

try:
    cursor.execute(
        """
        INSERT INTO users (username, password_hash)
        VALUES (%s, %s)
        """,
        (username, password_hash)
    )

    connection.commit()
    print("Login account created successfully!")

except Exception as error:
    connection.rollback()
    print("Could not create account:", error)

finally:
    cursor.close()
    connection.close()
