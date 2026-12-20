import os
from pathlib import Path

from dotenv import load_dotenv

# NODEMCU_BASE_URL = "http://192.168.137.114"

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env", override=True)  # reads DB_* and other settings from .env if present

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-only-insecure-key-change-me")
DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"
ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "accounts",
    "therapy",
    "devices",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "rehab_project.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "rehab_project.wsgi.application"

# PostgreSQL is enabled only when an explicit host is supplied.  A new clone
# always works with SQLite, so `migrate` never depends on external credentials.
if os.environ.get("DB_HOST"):
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.environ.get("DB_NAME", "postgres"),
            "USER": os.environ["DB_USER"],          # postgres.<project-ref>
            "PASSWORD": os.environ["DB_PASSWORD"],
            "HOST": os.environ["DB_HOST"],          # aws-0-<region>.pooler.supabase.com
            "PORT": os.environ.get("DB_PORT", "5432"),
            "CONN_MAX_AGE": 60,
            "OPTIONS": {"sslmode": "require"},
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
            "STATIC_ROOT": BASE_DIR / "staticfiles"
        }
    }

AUTH_USER_MODEL = "accounts.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "role_redirect"
LOGOUT_REDIRECT_URL = "login"

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"

STATICFILES_DIRS = [
    BASE_DIR / "static",
]

STATIC_ROOT = BASE_DIR / "staticfiles"

STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}
# RehabFlex exercise-category model (scikit-learn pickle) and its demo dataset
ML_MODEL_PATH = BASE_DIR / "ml_models" / "rehabflex_model.pkl"
ML_DEMO_DATA_PATH = BASE_DIR / "data" / "rehabflex_demo_data.csv"

# Optional integrations.  Keeping these blank means the dashboard remains
# fully usable in demo mode when the ESP32 or Ollama are disconnected.
# NODEMCU_BASE_URL is the preferred name; ESP32_BASE_URL remains as a legacy fallback.
# NODEMCU_BASE_URL = os.environ.get("NODEMCU_BASE_URL", os.environ.get("ESP32_BASE_URL", "")).rstrip("/")
NODEMCU_BASE_URL = "http://192.168.137.32"
ESP32_BASE_URL = NODEMCU_BASE_URL  # backwards compatibility for older integrations
# Prototype command range. Calibrate each servo/linkage before attaching the glove to a hand.
SERVO_MIN_ANGLE = int(os.environ.get("SERVO_MIN_ANGLE", "0"))
SERVO_MAX_ANGLE = int(os.environ.get("SERVO_MAX_ANGLE", "180"))
SERVO_MOVE_TIMEOUT = float(os.environ.get("SERVO_MOVE_TIMEOUT", "20"))
SERVO_OPEN_ANGLE = int(os.environ.get("SERVO_OPEN_ANGLE", "82"))
SERVO_CLOSE_ANGLE = int(os.environ.get("SERVO_CLOSE_ANGLE", "98"))
OLLAMA_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "llama3.2:3b")

MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

from django.contrib.messages import constants as _m  # noqa: E402
MESSAGE_TAGS = {_m.ERROR: "danger"}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = True

