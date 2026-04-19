# database.py
import mysql.connector
from mysql.connector import Error
from DataBase.config import Config

def get_connection():
    """Establece y retorna una conexión a la base de datos MySQL"""
    try:
        connection = mysql.connector.connect(
            host=Config.MYSQL_HOST,
            user=Config.MYSQL_USER,
            password=Config.MYSQL_PASSWORD,
            database=Config.MYSQL_DATABASE,
            port=Config.MYSQL_PORT
        )
        return connection
    except Error as e:
        print(f"Error al conectar a MySQL: {e}")
        return None

def execute_query(query, params=None, fetch_one=False, fetch_all=False):
    """Ejecuta una consulta SQL y retorna los resultados"""
    connection = get_connection()
    if not connection:
        return None
    
    cursor = connection.cursor(dictionary=True)
    
    try:
        cursor.execute(query, params or ())
        
        if fetch_one:
            result = cursor.fetchone()
        elif fetch_all:
            result = cursor.fetchall()
        else:
            connection.commit()
            result = cursor.lastrowid
        
        return result
    except Error as e:
        print(f"Error en la consulta: {e}")
        connection.rollback()
        return None
    finally:
        cursor.close()
        connection.close()