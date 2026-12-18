import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR/".env")

APP_ENVIRONMENT = os.getenv("APP_ENVIRONMENT", "local")

# Database selection: set DB_ENGINE=sqlite for a local, file-based database
# (useful when a local PostgreSQL server is not available). Default keeps
# PostgreSQL for production-like setups.
DB_ENGINE = os.getenv("DB_ENGINE", "postgres").lower()

if DB_ENGINE == "sqlite":
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / os.getenv("SQLITE_NAME", "db.sqlite3"),
        }
    }
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.postgresql',
            'NAME': os.getenv("DB_NAME", "zo_dev"),
            'USER': os.getenv("DB_USER", "postgres"),
            'PASSWORD': os.getenv("DB_PASSWORD", ""),
            'HOST': os.getenv("DB_HOST", "127.0.0.1"),
            'PORT': os.getenv("DB_PORT", "5432"),
        }
    }

MATERIAL_CODE = 'ZO'

AWS_ACCESS_KEY_ID = os.getenv("AWS_ACCESS_KEY_ID", "")
AWS_SECRET_ACCESS_KEY = os.getenv("AWS_SECRET_ACCESS_KEY", "")
AWS_BUCKET_NAME = os.getenv("AWS_BUCKET_NAME", "zoieng-media")
AWS_S3_REGION_NAME = os.getenv("AWS_S3_REGION_NAME", "ap-south-1")

if APP_ENVIRONMENT == 'local':
    MEDIA_PATH = "local/media"
elif APP_ENVIRONMENT == 'development':
    MEDIA_PATH = "dev/media"
elif APP_ENVIRONMENT == "production":
    MEDIA_PATH = "production/media"
else:
    MEDIA_PATH = "local/media"

MEDIA_URL = f'https://{AWS_BUCKET_NAME}.s3.{AWS_S3_REGION_NAME}.amazonaws.com/{MEDIA_PATH}/'

LOGIN_EMAIL = os.getenv("LOGIN_EMAIL", 'sales@zoieng.com')
LOGIN_PASSWORD = os.getenv("LOGIN_PASSWORD", "")
NO_REPLY_EMAIL = "no-reply@zoieng.com"

COMPANY_NAME = 'Zoieng'
COMPANY_ADDRESS_LINE1 = 'Dubai kurukku santhu'
COMPANY_ADDRESS_LINE2 = 'Dubai main road'
COMPANY_CITY = 'Dubai'
COMPANY_COUNTRY = 'UAE'
COMPANY_PHONE = 8907654321
DEFAULT_FROM_EMAIL = 'sales@zoieng.com'
COMPANY_WEBSITE = 'zoieng-dev-ui.zoieng.com'

COMPANY_ADDRESS_UAE = [
    'Dubai kurukku santhu',
    'Dubai main road',
    "Dubai, UAE",
]
COMPANY_ADDRESS_INDIA = [
    'Chozhadesam',
    'Thanjavur ',
    'Tamil Nadu, India',
]

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEN_MODEL = os.getenv("GEN_MODEL", "gemini-3.5-flash")
EMBED_MODEL = os.getenv("EMBED_MODEL", "gemini-embedding-001")
RAG_TOP_K = 4

BATCH_SIZE = 50
RETRYABLE = {429, 500, 503}
MAX_ATTEMPTS = 6

MAX_CHARS = 1500
MIN_CHARS = 100