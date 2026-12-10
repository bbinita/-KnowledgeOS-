"""Base settings shared by every environment.

Configuration is environment-driven (12-factor). Secrets never live in source.
"""

import os
from pathlib import Path

import environ

# backend/config/settings/base.py -> backend/
BASE_DIR = Path(__file__).resolve().parent.parent.parent
# Local checkouts keep media/ and staticfiles/ at the repository root. The
# container image sets PROJECT_ROOT=/app so those paths match the image layout
# instead of resolving to /media and /staticfiles.
PROJECT_ROOT = Path(os.environ.get("PROJECT_ROOT", BASE_DIR.parent))

env = environ.Env(
    DEBUG=(bool, False),
    ALLOWED_HOSTS=(list, ["localhost", "127.0.0.1"]),
    CSRF_TRUSTED_ORIGINS=(list, []),
    MAX_UPLOAD_SIZE_MB=(int, 25),
)
environ.Env.read_env(PROJECT_ROOT / ".env")

SECRET_KEY = env("SECRET_KEY", default="insecure-dev-key")
DEBUG = env("DEBUG")
ALLOWED_HOSTS = env("ALLOWED_HOSTS")
CSRF_TRUSTED_ORIGINS = env("CSRF_TRUSTED_ORIGINS")

# ---------------------------------------------------------------------------
# Applications
# ---------------------------------------------------------------------------
DJANGO_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]

THIRD_PARTY_APPS = [
    "rest_framework",
    "drf_spectacular",
]

LOCAL_APPS = [
    "apps.accounts",
    "apps.workspaces",
    "apps.documents",
    "apps.retrieval",
    "apps.rag",
    "apps.conversations",
    "apps.research",
    "apps.evaluation",
    "apps.feedback",
    "apps.audit",
    "apps.agent",
]

INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    # Serve collected admin/static assets without a second web server. The
    # frontend container handles the SPA and proxies API traffic.
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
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

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------
DATABASES = {
    "default": env.db(
        "DATABASE_URL",
        default="postgres://knowledgeos:knowledgeos_dev_password@127.0.0.1:5436/knowledgeos",
    )
}
DATABASES["default"]["CONN_MAX_AGE"] = 60
DATABASES["default"]["ATOMIC_REQUESTS"] = False

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_USER_MODEL = "accounts.User"

# ---------------------------------------------------------------------------
# Auth / sessions
# ---------------------------------------------------------------------------
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
# The SPA must read the CSRF cookie to echo it in the X-CSRFToken header.
CSRF_COOKIE_HTTPONLY = False
SESSION_COOKIE_AGE = 60 * 60 * 24 * 14  # two weeks

# ---------------------------------------------------------------------------
# REST framework
# ---------------------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_PAGINATION_CLASS": "apps.common.pagination.DefaultPagination",
    "PAGE_SIZE": 20,
    "EXCEPTION_HANDLER": "apps.common.exceptions.api_exception_handler",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_THROTTLE_RATES": {
        "auth": env("THROTTLE_AUTH", default="10/min"),
        "ask": env("THROTTLE_ASK", default="30/min"),
        "upload": env("THROTTLE_UPLOAD", default="60/hour"),
        "research": env("THROTTLE_RESEARCH", default="20/hour"),
        "feedback": env("THROTTLE_FEEDBACK", default="60/hour"),
    },
    "DEFAULT_RENDERER_CLASSES": (
        ["rest_framework.renderers.JSONRenderer", "rest_framework.renderers.BrowsableAPIRenderer"]
        if DEBUG
        else ["rest_framework.renderers.JSONRenderer"]
    ),
}

# Throttle counters need a shared cache in production. Redis DB 1 is kept
# separate from Celery's broker (DB 0).
CACHES = {
    "default": {
        "BACKEND": env(
            "CACHE_BACKEND",
            default="django.core.cache.backends.redis.RedisCache",
        ),
        "LOCATION": env("CACHE_URL", default="redis://127.0.0.1:6382/1"),
        "TIMEOUT": 300,
    }
}

SPECTACULAR_SETTINGS = {
    "TITLE": "KnowledgeOS API",
    "DESCRIPTION": "Workspaces, documents, grounded RAG, conversations and research reports.",
    "VERSION": "0.1.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
}

# ---------------------------------------------------------------------------
# Storage
# ---------------------------------------------------------------------------
STATIC_URL = "/static/"
STATIC_ROOT = PROJECT_ROOT / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage",
    },
}
MEDIA_ROOT = PROJECT_ROOT / "media"
MEDIA_URL = "/media/"
# Uploaded documents are never served by the static handler; access goes through
# an authorized API download view.
DOCUMENTS_ROOT = MEDIA_ROOT / "documents"

MAX_UPLOAD_SIZE_MB = env("MAX_UPLOAD_SIZE_MB")

# Per-workspace storage guardrails. They protect the shared database and disk
# from a single workspace (or a runaway client) exhausting capacity. Set to 0
# to disable a limit explicitly.
WORKSPACE_MAX_DOCUMENTS = env.int("WORKSPACE_MAX_DOCUMENTS", default=500)
WORKSPACE_MAX_STORAGE_MB = env.int("WORKSPACE_MAX_STORAGE_MB", default=5120)

DATA_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024  # non-file form fields
FILE_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024  # spool larger files to disk
FILE_UPLOAD_PERMISSIONS = 0o640

# ---------------------------------------------------------------------------
# i18n
# ---------------------------------------------------------------------------
LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

# ---------------------------------------------------------------------------
# Ingestion and RAG
# ---------------------------------------------------------------------------
# Chunking is a strategy, not a magic constant: these values are measured in
# Phase 4 but exposed now so experiments do not require code edits.
CHUNK_SIZE_CHARS = env.int("CHUNK_SIZE_CHARS", default=1400)
CHUNK_OVERLAP_CHARS = env.int("CHUNK_OVERLAP_CHARS", default=200)
CHUNK_MIN_CHARS = env.int("CHUNK_MIN_CHARS", default=120)
CHUNK_RESPECT_PAGE_BOUNDARIES = env.bool("CHUNK_RESPECT_PAGE_BOUNDARIES", default=True)

# Embeddings run locally by default: document text never leaves the machine.
EMBEDDING_PROVIDER = env(
    "EMBEDDING_PROVIDER",
    default="apps.integrations.embeddings.fastembed_provider.FastEmbedProvider",
)
EMBEDDING_MODEL = env("EMBEDDING_MODEL", default="BAAI/bge-small-en-v1.5")
EMBEDDING_DIMENSIONS = env.int("EMBEDDING_DIMENSIONS", default=384)
EMBEDDING_BATCH_SIZE = env.int("EMBEDDING_BATCH_SIZE", default=32)
EMBEDDING_CACHE_DIR = env("EMBEDDING_CACHE_DIR", default=str(PROJECT_ROOT / ".cache" / "fastembed"))

# Generation uses any OpenAI-compatible endpoint (OpenAI, Groq, Gemini, Ollama).
OPENAI_API_KEY = env("OPENAI_API_KEY", default="")
OPENAI_BASE_URL = env("OPENAI_BASE_URL", default="")
OPENAI_CHAT_MODEL = env("OPENAI_CHAT_MODEL", default="gpt-4.1-mini")
OPENAI_TIMEOUT_SECONDS = env.float("OPENAI_TIMEOUT_SECONDS", default=60.0)
RAG_CHAT_PROVIDER = env(
    "RAG_CHAT_PROVIDER",
    default="apps.integrations.llm.openai_provider.OpenAIChatProvider",
)

RAG_TOP_K = env.int("RAG_TOP_K", default=6)
RAG_CANDIDATE_K = env.int("RAG_CANDIDATE_K", default=30)
RAG_MIN_SIMILARITY = env.float("RAG_MIN_SIMILARITY", default=0.25)
RAG_RRF_K = env.int("RAG_RRF_K", default=60)
RAG_MAX_CONTEXT_CHARS = env.int("RAG_MAX_CONTEXT_CHARS", default=9000)
RAG_TEMPERATURE = env.float("RAG_TEMPERATURE", default=0.1)
RAG_MAX_OUTPUT_TOKENS = env.int("RAG_MAX_OUTPUT_TOKENS", default=700)

# A freshly uploaded document is queued as soon as its transaction commits.
INGEST_ON_UPLOAD = env.bool("INGEST_ON_UPLOAD", default=True)

# ---------------------------------------------------------------------------
# Conversations (Phase 3)
# ---------------------------------------------------------------------------
# Follow-up questions never send the full transcript. The model receives a
# rolling summary plus the most recent turns, both character-bounded.
CONVERSATION_CONTEXT_MESSAGES = env.int("CONVERSATION_CONTEXT_MESSAGES", default=8)
CONVERSATION_CONTEXT_CHARS = env.int("CONVERSATION_CONTEXT_CHARS", default=4000)
CONVERSATION_MESSAGE_CHARS = env.int("CONVERSATION_MESSAGE_CHARS", default=1200)
# Start summarizing once unsummarized turns exceed the recent window by this
# many messages, so the summary covers the gap before the recent window.
CONVERSATION_SUMMARY_TRIGGER_EXTRA = env.int("CONVERSATION_SUMMARY_TRIGGER_EXTRA", default=4)
CONVERSATION_SUMMARY_BATCH_MESSAGES = env.int("CONVERSATION_SUMMARY_BATCH_MESSAGES", default=20)
CONVERSATION_SUMMARY_MAX_CHARS = env.int("CONVERSATION_SUMMARY_MAX_CHARS", default=6000)

# ---------------------------------------------------------------------------
# Research briefs and reports (Phase 3)
# ---------------------------------------------------------------------------
# Each map step is bounded; long documents are processed in batches and very
# large documents are evenly sampled, with the cap recorded in metadata.
RESEARCH_BATCH_CHARS = env.int("RESEARCH_BATCH_CHARS", default=6000)
RESEARCH_MAX_BATCHES_PER_DOCUMENT = env.int("RESEARCH_MAX_BATCHES_PER_DOCUMENT", default=8)
RESEARCH_MAX_FINDINGS = env.int("RESEARCH_MAX_FINDINGS", default=12)
RESEARCH_MAX_GLOSSARY = env.int("RESEARCH_MAX_GLOSSARY", default=20)
RESEARCH_MAX_FLASHCARDS = env.int("RESEARCH_MAX_FLASHCARDS", default=16)
RESEARCH_MAX_QUIZ = env.int("RESEARCH_MAX_QUIZ", default=10)
RESEARCH_MAX_EVIDENCE = env.int("RESEARCH_MAX_EVIDENCE", default=24)
RESEARCH_STUDY_CHARS = env.int("RESEARCH_STUDY_CHARS", default=8000)
RESEARCH_MAX_OUTPUT_TOKENS = env.int("RESEARCH_MAX_OUTPUT_TOKENS", default=1400)
RESEARCH_TEMPERATURE = env.float("RESEARCH_TEMPERATURE", default=0.1)

# ---------------------------------------------------------------------------
# Research agent (bounded plan → search → collect → report)
# ---------------------------------------------------------------------------
# These caps define the worst-case cost of one run: at most two provider calls
# and AGENT_MAX_QUERIES retrieval calls.
AGENT_MAX_QUERIES = env.int("AGENT_MAX_QUERIES", default=4)
AGENT_TOP_K_PER_QUERY = env.int("AGENT_TOP_K_PER_QUERY", default=2)
AGENT_MAX_EVIDENCE = env.int("AGENT_MAX_EVIDENCE", default=10)
AGENT_MAX_OUTPUT_TOKENS = env.int("AGENT_MAX_OUTPUT_TOKENS", default=800)
AGENT_TEMPERATURE = env.float("AGENT_TEMPERATURE", default=0.1)

# ---------------------------------------------------------------------------
# Celery
# ---------------------------------------------------------------------------
CELERY_BROKER_URL = env("REDIS_URL", default="redis://127.0.0.1:6382/0")
CELERY_RESULT_BACKEND = CELERY_BROKER_URL
CELERY_TASK_SERIALIZER = "json"
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_ALWAYS_EAGER = False
CELERY_TASK_TRACK_STARTED = True
CELERY_TASK_TIME_LIMIT = 15 * 60
CELERY_TASK_SOFT_TIME_LIMIT = 12 * 60

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {
            "format": "{levelname} {asctime} {name} {message}",
            "style": "{",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "verbose",
        },
    },
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {
        "django.request": {"handlers": ["console"], "level": "WARNING", "propagate": False},
        "apps": {
            "handlers": ["console"],
            "level": "DEBUG" if DEBUG else "INFO",
            "propagate": False,
        },
    },
}
