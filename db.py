
import mysql.connector
from mysql.connector import Error


def get_connection():
    try:
        connection = mysql.connector.connect(
            host="localhost",
            user="root",
            password="NewPass@123",
            database="gatelog_db"
        )

        return connection

    except Error as error:
        print("Database connection failed:", error)
        return None
