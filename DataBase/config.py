# config.py
import os
    
class Config:
    MYSQL_HOST = 'localhost'
    MYSQL_USER = 'root'
    MYSQL_PASSWORD = 'caballero2.0'
    MYSQL_DATABASE = 'ControleSport'
    MYSQL_PORT = 3306
    
    # Correo
    MAIL_SERVER = 'smtp.gmail.com'
    MAIL_PORT = 587
    MAIL_USE_TLS = True
    MAIL_USE_SSL = False
    MAIL_USERNAME = 'angelrafaelreyesgonzalez@gmail.com'
    MAIL_PASSWORD = 'ukdu ugvv pbkc jueu'  
    MAIL_DEFAULT_SENDER = 'angelrafaelreyesgonzalez@gmail.com'
    SECRET_KEY = 'controlesport_secret_key_2024'