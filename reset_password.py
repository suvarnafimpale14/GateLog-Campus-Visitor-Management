from db import get_connection
from werkzeug.security import generate_password_hash

username = input("Enter your existing username: ")
new_password = input("Enter your new password: ")

connection = get_connection()

if connection:
    cursor = connection.cursor()

    password_hash = generate_password_hash(new_password)

    cursor.execute(
        "UPDATE users SET password_hash = %s WHERE username = %s",
        (password_hash, username)
    )

    connection.commit()

    if cursor.rowcount > 0:
        print("Password reset successfully!")
    else:
        print("Username not found.")

    cursor.close()
    connection.close()