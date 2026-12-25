import os
import urllib.parse
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DEBUG = os.getenv("NEXO_DEBUG", "1") == "1"
SECRET_KEY = os.getenv("NEXO_SECRET_KEY", "dev-only-change-this-key-before-deployment")
if not DEBUG and SECRET_KEY == "dev-only-change-this-key-before-deployment":
    raise ImproperlyConfigured("NEXO_SECRET_KEY deve ser configurada quando NEXO_DEBUG=0.")
ALLOWED_HOSTS = [host.strip() for host in os.getenv("NEXO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if host.strip()]
PORTAL_TRANSPARENCIA_API_KEY = os.getenv("PORTAL_TRANSPARENCIA_API_KEY", "")
NEXO_TOKEN_TTL_SECONDS = int(os.getenv("NEXO_TOKEN_TTL_SECONDS", "43200"))
if NEXO_TOKEN_TTL_SECONDS <= 0:
    raise ImproperlyConfigured("NEXO_TOKEN_TTL_SECONDS deve ser maior que zero.")

# Assistente local com Ollama (opcional, desligado por padrão).
# Pensado para uso local: o Ollama roda na máquina do operador e não é
# alcançável a partir de um deploy remoto (ex.: Render). Ver docs/OLLAMA.md.
NEXO_OLLAMA_ENABLED = os.getenv("NEXO_OLLAMA_ENABLED", "0").strip().lower() in {"1", "true", "yes"}
NEXO_OLLAMA_BASE_URL = os.getenv("NEXO_OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
NEXO_OLLAMA_MODEL = os.getenv("NEXO_OLLAMA_MODEL", "llama3.1:8b")
NEXO_OLLAMA_TIMEOUT_SECONDS = float(os.getenv("NEXO_OLLAMA_TIMEOUT_SECONDS", "120"))
# Arquitetura econômica (2026-12-24): banco guarda só normalizado/hash/metadados.
# metadata_only (padrão) | external (gzip fora do banco) | postgres (legado, caro)
NEXO_EVIDENCE_PAYLOAD_MODE = os.getenv("NEXO_EVIDENCE_PAYLOAD_MODE", "metadata_only").strip().lower()
NEXO_DB_BUDGET_MB = float(os.getenv("NEXO_DB_BUDGET_MB", "450"))
NEXO_DB_WARN_PERCENT = float(os.getenv("NEXO_DB_WARN_PERCENT", "70"))
NEXO_DB_STOP_PERCENT = float(os.getenv("NEXO_DB_STOP_PERCENT", "85"))
NEXO_EVIDENCE_RAW_RETENTION_DAYS = int(os.getenv("NEXO_EVIDENCE_RAW_RETENTION_DAYS", "30"))
NEXO_SOURCE_RECORD_LIMIT = int(os.getenv("NEXO_SOURCE_RECORD_LIMIT", "5000"))
if NEXO_OLLAMA_TIMEOUT_SECONDS <= 0:
    raise ImproperlyConfigured("NEXO_OLLAMA_TIMEOUT_SECONDS deve ser maior que zero.")

INSTALLED_APPS = [
    "django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes",
    "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles",
    "rest_framework", "rest_framework.authtoken", "corsheaders", "core",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "nexo.urls"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [], "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request", "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]
WSGI_APPLICATION = "nexo.wsgi.application"
DATABASE_URL = os.getenv("DATABASE_URL", "")
# Modo do banco: "sqlite" (snapshot gerado pelo GitHub Actions e baixado na
# inicialização; sem banco hospedado, custo zero) ou PostgreSQL via DATABASE_URL.
NEXO_DB_MODE = os.getenv("NEXO_DB_MODE", "").strip().lower()
if NEXO_DB_MODE not in {"", "sqlite", "postgres"}:
    raise ImproperlyConfigured("NEXO_DB_MODE deve ser 'sqlite' ou 'postgres'.")
NEXO_SQLITE_PATH = Path(os.getenv("NEXO_SQLITE_PATH", str(BASE_DIR / "db.sqlite3"))).expanduser()
if NEXO_DB_MODE == "sqlite":
    # Em produção o arquivo vive em disco efêmero e é recriado a cada início a
    # partir do snapshot: dados públicos são reconstruíveis, gravações locais não persistem.
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.sqlite3", "NAME": NEXO_SQLITE_PATH,
        "OPTIONS": {"timeout": 30, "init_command": "PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;"},
    }}
else:
    if not DEBUG and not DATABASE_URL.startswith(("postgres://", "postgresql://")):
        raise ImproperlyConfigured("DATABASE_URL PostgreSQL deve ser configurada em produção (ou use NEXO_DB_MODE=sqlite com snapshot).")
    if DATABASE_URL.startswith(("postgres://", "postgresql://")):
        parsed = urllib.parse.urlparse(DATABASE_URL)
        DATABASES = {"default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": parsed.path.lstrip("/"), "USER": parsed.username or "",
            "PASSWORD": parsed.password or "", "HOST": parsed.hostname or "",
            "PORT": parsed.port or 5432,
            "OPTIONS": {"sslmode": os.getenv("DB_SSLMODE", "prefer")},
        }}
    else:
        DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LANGUAGE_CODE = "pt-br"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True
STATIC_URL = "/static/"
STATIC_ROOT = Path(os.getenv("NEXO_STATIC_ROOT", str(BASE_DIR / "staticfiles"))).expanduser()

default_storage = {"BACKEND": "django.core.files.storage.FileSystemStorage"}
STORAGES = {
    "default": default_storage,
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}
MEDIA_URL = "/media/"
MEDIA_ROOT = Path(os.getenv("NEXO_MEDIA_ROOT", str(BASE_DIR / "media"))).expanduser()

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = os.getenv("NEXO_SECURE_SSL_REDIRECT", "0") == "1"
SESSION_COOKIE_SECURE = os.getenv("NEXO_SESSION_COOKIE_SECURE", "0") == "1"
CSRF_COOKIE_SECURE = os.getenv("NEXO_CSRF_COOKIE_SECURE", "0") == "1"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
SECURE_HSTS_SECONDS = int(os.getenv("NEXO_HSTS_SECONDS", "0"))
SECURE_HSTS_INCLUDE_SUBDOMAINS = os.getenv("NEXO_HSTS_INCLUDE_SUBDOMAINS", "0") == "1"
SECURE_HSTS_PRELOAD = os.getenv("NEXO_HSTS_PRELOAD", "0") == "1"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in os.getenv("NEXO_CSRF_TRUSTED_ORIGINS", "").split(",")
    if origin.strip()
]
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
REST_FRAMEWORK = {
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "core.authentication.ExpiringTokenAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PAGINATION_CLASS": "core.pagination.StandardResultsSetPagination",
    "PAGE_SIZE": 25,
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.AnonRateThrottle", "rest_framework.throttling.UserRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {"anon": "60/hour", "user": "1200/hour"},
}
CORS_ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "NEXO_CORS_ALLOWED_ORIGINS",
        "http://localhost:8000,http://127.0.0.1:8000,http://localhost:5500,http://127.0.0.1:5500,http://localhost:8080,http://127.0.0.1:8080",
    ).split(",")
    if origin.strip()
]
