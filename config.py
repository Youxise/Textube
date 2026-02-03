"""
Configuration file for Textube application
"""
import os

# Flask Configuration
DEBUG = True
SECRET_KEY = os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production')
WTF_CSRF_ENABLED = True

# Rate Limiting
RATELIMIT_STORAGE_URL = os.environ.get('RATELIMIT_STORAGE_URL', 'memory://')
RATELIMIT_DEFAULT = "100 per day, 10 per hour"

# CORS Configuration
CORS_ORIGINS = os.environ.get('CORS_ORIGINS', '*').split(',')

# File Upload Configuration
UPLOAD_FOLDER = 'uploads'
MAX_CONTENT_LENGTH = 500 * 1024 * 1024  # 500 MB max file size
ALLOWED_EXTENSIONS = {'mp4', 'mp3', 'mkv', 'wav', 'avi', 'mov', 'flac'}

# Elasticsearch Configuration
ELASTICSEARCH_URL = os.environ.get('ELASTICSEARCH_URL', 'http://localhost:9200')
ELASTICSEARCH_INDEX = os.environ.get('ELASTICSEARCH_INDEX', 'transcriptions')
ELASTICSEARCH_TIMEOUT = 30
ELASTICSEARCH_MAX_WAIT_TIME = 60

# Whisper Configuration
WHISPER_MODEL = os.environ.get('WHISPER_MODEL', 'base')  # tiny, base, small, medium, large
WHISPER_DEVICE = os.environ.get('WHISPER_DEVICE', 'cpu')  # cpu or cuda
WHISPER_FP16 = os.environ.get('WHISPER_FP16', 'False').lower() == 'true'  # GPU acceleration

# Cache Configuration
ENABLE_CACHE = os.environ.get('ENABLE_CACHE', 'True').lower() == 'true'
CACHE_FOLDER = 'cache'
CACHE_MAX_AGE_DAYS = int(os.environ.get('CACHE_MAX_AGE_DAYS', '30'))  # Expire cache after X days

# Download Optimization
YOUTUBE_DOWNLOAD_AUDIO_ONLY = os.environ.get('YOUTUBE_AUDIO_ONLY', 'True').lower() == 'true'

# Search Configuration
MAX_SEARCH_RESULTS = 50  # Limiter le nombre de résultats retournés

# Logging Configuration
LOG_LEVEL = os.environ.get('LOG_LEVEL', 'INFO')
LOG_FORMAT = '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
