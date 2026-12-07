
import os
from decimal import Decimal

from dotenv import load_dotenv
from django.core.exceptions import ImproperlyConfigured

from pathlib import Path
load_dotenv()

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent


# Quick-start development settings - unsuitable for production
# See https://docs.djangoproject.com/en/6.1/howto/deployment/checklist/

def _env_bool(name, default=False):
    value = os.getenv(name)
    if value is None:
        return default
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ImproperlyConfigured(f"{name} must be a boolean value.")


def _env_list(name, default):
    value = os.getenv(name)
    if value is None:
        return list(default)
    return [item.strip() for item in value.split(",") if item.strip()]


def _env_int(name, default):
    value = os.getenv(name)
    if value is None or value == "":
        return default
    try:
        return int(value)
    except ValueError as exc:
        raise ImproperlyConfigured(f"{name} must be an integer.") from exc


def _env_float(name, default):
    value = os.getenv(name)
    if value is None or value == "":
        return default
    try:
        return float(value)
    except ValueError as exc:
        raise ImproperlyConfigured(f"{name} must be a number.") from exc


SECRET_KEY = os.getenv("DJANGO_SECRET_KEY")
if not SECRET_KEY:
    raise ImproperlyConfigured("DJANGO_SECRET_KEY must be set.")

DEBUG = _env_bool("DJANGO_DEBUG", False)
ALLOWED_HOSTS = _env_list("DJANGO_ALLOWED_HOSTS", ["localhost", "127.0.0.1"])

# Frontend origins allowed to call the API directly (cross-origin). The
# bundled frontend normally uses its same-origin proxy, so this is a safety
# net for direct calls to Django. Token auth is used, not cookies.
CORS_ALLOWED_ORIGINS = _env_list(
    "CORS_ALLOWED_ORIGINS",
    ["http://127.0.0.1:3000", "http://localhost:3000","http://127.0.0.1:3001", "http://localhost:3001"],
)
CSRF_TRUSTED_ORIGINS = [
    "http://127.0.0.1:3001",
    "http://localhost:3001",
    "http://127.0.0.1:3000",
    "http://localhost:3000",
]
CORS_ALLOW_HEADERS = [
    "accept",
    "accept-encoding",
    "authorization",
    "content-type",
    "dnt",
    "idempotency-key",
    "origin",
    "user-agent",
    "x-csrftoken",
    "x-requested-with",
    "x-banksahayak-service-key",
]
CORS_ALLOW_CREDENTIALS = False


# Application definition

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    "rest_framework",
    "rest_framework.authtoken",
    "corsheaders",
    'banking',
    'ai',
    "voice_assistant",
    'drf_spectacular',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    "corsheaders.middleware.CorsMiddleware",
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'


# Database
# https://docs.djangoproject.com/en/6.1/ref/settings/#databases

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.getenv("DB_NAME", "bank_sahayak"),
        "USER": os.getenv("DB_USER", "postgres"),
        "PASSWORD": os.getenv("DB_PASSWORD"),
        "HOST": os.getenv("DB_HOST", "localhost"),
        "PORT": os.getenv("DB_PORT", "5432"),
    }
}


# Password validation
# https://docs.djangoproject.com/en/6.1/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]


# Internationalization
# https://docs.djangoproject.com/en/6.1/topics/i18n/

LANGUAGE_CODE = 'en-us'

TIME_ZONE = 'UTC'

USE_I18N = True

USE_TZ = True


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/6.1/howto/static-files/

STATIC_URL = 'static/'


# Email
# https://docs.djangoproject.com/en/6.1/topics/email/#topic-email-configuration

MAILERS = {
    'default': {
        'BACKEND': 'django.core.mail.backends.console.EmailBackend',
    },
}


REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        'rest_framework.authentication.SessionAuthentication',
        "rest_framework.authentication.TokenAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    'DEFAULT_SCHEMA_CLASS': 'drf_spectacular.openapi.AutoSchema',
    "EXCEPTION_HANDLER": "banking.exceptions.exception_handler",
    "DEFAULT_THROTTLE_CLASSES": [
        "banking.throttles.AuthenticatedBankingThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "login": os.getenv("THROTTLE_LOGIN", "10/min"),
        "registration": os.getenv("THROTTLE_REGISTRATION", "5/min"),
        "banking": os.getenv("THROTTLE_BANKING", "120/min"),
        "financial_mutation": os.getenv("THROTTLE_FINANCIAL_MUTATION", "20/min"),
        "ai_chat": os.getenv("THROTTLE_AI_CHAT", "20/min"),
        "approval": os.getenv("THROTTLE_APPROVAL", "10/min"),
    },
    "DEFAULT_PAGINATION_CLASS": "banking.pagination.BankingPageNumberPagination",
}

API_PAGE_SIZE = _env_int("API_PAGE_SIZE", 20)
API_MAX_PAGE_SIZE = _env_int("API_MAX_PAGE_SIZE", 100)

SPECTACULAR_SETTINGS = {
    'TITLE': 'Bank Sahayak',
    'DESCRIPTION': 'API documentation for Bank Sahayak',
    'VERSION': '1.0.0',
    'SERVE_INCLUDE_SCHEMA': False,
}


AI_PROVIDER = os.getenv("AI_PROVIDER", "openai")

AI_MODEL = os.getenv("AI_MODEL", "gpt-4o-mini")

AI_API_KEY = os.getenv("AI_API_KEY")

AI_API_BASE = os.getenv("AI_API_BASE") or None

AI_TIMEOUT = _env_int("AI_TIMEOUT", 30)

AI_MAX_TOKENS = _env_int("AI_MAX_TOKENS", 1024)

AI_TEMPERATURE = _env_float("AI_TEMPERATURE", 0.2)

AI_MAX_TOOL_ROUNDS = _env_int("AI_MAX_TOOL_ROUNDS", 3)

AI_MAX_TOOL_CALLS = _env_int("AI_MAX_TOOL_CALLS", 5)

AI_MAX_HISTORY_TURNS = _env_int("AI_MAX_HISTORY_TURNS", 12)

# Help-guide retrieval (RAG). The vector index is built from
# docs/HELP_GUIDE.txt by: python manage.py build_help_index
AI_EMBEDDING_PROVIDER = os.getenv("AI_EMBEDDING_PROVIDER", AI_PROVIDER)

AI_EMBEDDING_MODEL = os.getenv(
    "AI_EMBEDDING_MODEL",
    (
        "nomic-embed-text"
        if AI_EMBEDDING_PROVIDER == "ollama"
        else "text-embedding-3-small"
    ),
)

HELP_GUIDE_PATH = os.getenv(
    "HELP_GUIDE_PATH",
    str(BASE_DIR / "docs" / "HELP_GUIDE.txt"),
)

HELP_VECTOR_DB_PATH = os.getenv(
    "HELP_VECTOR_DB_PATH",
    str(BASE_DIR / "ai" / "knowledge" / "help_vectors.sqlite3"),
)

HELP_RETRIEVAL_TOP_K = _env_int("HELP_RETRIEVAL_TOP_K", 3)

ALLOW_PUBLIC_REGISTRATION = _env_bool("ALLOW_PUBLIC_REGISTRATION", False)
ENABLE_LEGACY_AI = _env_bool("ENABLE_LEGACY_AI", False)

# The FastAPI orchestration service must present this separate secret for
# sensitive agent-controlled operations. Missing configuration fails closed.
BANK_SAHAYAK_SERVICE_KEY = os.getenv("BANK_SAHAYAK_SERVICE_KEY", "")
REQUIRE_INTERNAL_SERVICE_AUTH = _env_bool("REQUIRE_INTERNAL_SERVICE_AUTH", True)

# Human-in-the-loop approval workflow for AI-initiated banking writes.
# The OTP delivery backend is pluggable: the console backend is for local
# development and prints the code to the server console. The fixed demo code
# is honoured only by that console backend.
APPROVAL_OTP_BACKEND = os.getenv(
    "APPROVAL_OTP_BACKEND",
    "banking.approvals.otp.ConsoleOTPBackend",
)
APPROVAL_DEV_OTP_CODE = os.getenv(
    "APPROVAL_DEV_OTP_CODE",
    "123456" if DEBUG else "",
)
APPROVAL_OTP_TTL_SECONDS = _env_int("APPROVAL_OTP_TTL_SECONDS", 300)
APPROVAL_OTP_MAX_ATTEMPTS = _env_int("APPROVAL_OTP_MAX_ATTEMPTS", 5)
APPROVAL_OTP_MAX_SENDS = _env_int("APPROVAL_OTP_MAX_SENDS", 3)
APPROVAL_AUTH_MAX_ATTEMPTS = _env_int("APPROVAL_AUTH_MAX_ATTEMPTS", 5)
APPROVAL_MAX_OPERATION_AMOUNT = Decimal(
    os.getenv("APPROVAL_MAX_OPERATION_AMOUNT", "50000")
)
APPROVAL_DAILY_OPERATION_LIMIT = Decimal(
    os.getenv("APPROVAL_DAILY_OPERATION_LIMIT", "100000")
)

SESSION_COOKIE_SECURE = _env_bool("SESSION_COOKIE_SECURE", False)
CSRF_COOKIE_SECURE = _env_bool("CSRF_COOKIE_SECURE", False)
SECURE_SSL_REDIRECT = _env_bool("SECURE_SSL_REDIRECT", False)
