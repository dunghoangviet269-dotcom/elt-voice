import os

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY', 'elt-voice-secret-key-v2')
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL', 'sqlite:///elt_voice_v2.db')
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    UPLOAD_FOLDER = os.environ.get('UPLOAD_FOLDER', 'app/static/uploads')
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024
    GEMINI_API_KEY = os.environ.get('GEMINI_API_KEY', '')