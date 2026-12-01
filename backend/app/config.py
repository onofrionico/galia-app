import os
from datetime import timedelta

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'dev-secret-key-change-in-production'
    GOOGLE_CLIENT_ID = os.environ.get('GOOGLE_CLIENT_ID')
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    
    database_url = os.environ.get('DATABASE_URL') or 'postgresql://galia_user:dev_password@localhost:5432/galia_db'
    if database_url.startswith('postgres://'):
        database_url = database_url.replace('postgres://', 'postgresql://', 1)
    SQLALCHEMY_DATABASE_URI = database_url
    
    SESSION_COOKIE_SECURE = False
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    PERMANENT_SESSION_LIFETIME = timedelta(days=7)
    
    CORS_ORIGINS = os.environ.get('CORS_ORIGINS', 'http://localhost:5173,http://localhost:5174,http://localhost:5175').split(',')

    # Intentos fallidos de login por IP antes de bloquear, y la ventana en segundos. 0 lo desactiva.
    LOGIN_MAX_FAILED_ATTEMPTS = int(os.environ.get('LOGIN_MAX_FAILED_ATTEMPTS', '10'))
    LOGIN_FAILED_WINDOW_SECONDS = int(os.environ.get('LOGIN_FAILED_WINDOW_SECONDS', '900'))

    # Headers con la IP real del cliente, en orden (los pone Cloudflare delante de Render).
    # Sin definir: CF-Connecting-IP y True-Client-IP. Vacío: solo X-Forwarded-For (último) o la conexión.
    CLIENT_IP_HEADERS = os.environ.get('CLIENT_IP_HEADERS')

    # Tamaño máximo de un pedido: frena cuerpos gigantes que llenen la memoria. Los públicos, mucho menos.
    MAX_CONTENT_LENGTH = int(os.environ.get('MAX_CONTENT_LENGTH_MB', '25')) * 1024 * 1024
    PUBLIC_MAX_CONTENT_LENGTH = int(os.environ.get('PUBLIC_MAX_CONTENT_LENGTH_KB', '64')) * 1024

    # Cena: lugares que una misma IP puede tener apartados sin pagar a la vez (0 lo desactiva),
    # y reservas que puede crear por hora.
    DINNER_MAX_PENDING_SEATS_PER_IP = int(os.environ.get('DINNER_MAX_PENDING_SEATS_PER_IP', '15'))
    DINNER_RESERVATIONS_PER_IP_HOUR = int(os.environ.get('DINNER_RESERVATIONS_PER_IP_HOUR', '6'))

class DevelopmentConfig(Config):
    DEBUG = True
    SQLALCHEMY_ECHO = True

class ProductionConfig(Config):
    DEBUG = False
    SESSION_COOKIE_SECURE = True
    SESSION_COOKIE_SAMESITE = 'None'
    SQLALCHEMY_ECHO = False

class TestingConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'
    # Con el costo por defecto (12) cada usuario de test + login tarda ~0,5 s.
    BCRYPT_LOG_ROUNDS = 4

config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'testing': TestingConfig,
    'default': DevelopmentConfig
}
