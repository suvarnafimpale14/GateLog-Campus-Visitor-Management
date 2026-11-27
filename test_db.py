
from db import get_connection

connection = get_connection()

if connection:
    print("Database connected successfully!")
    connection.close()
else:
    print("Connection failed. Check your settings.")
