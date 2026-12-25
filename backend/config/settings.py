"""
Django settings for AquaLedger360.
"""

from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import environ

from celery.schedules import crontab


# --------------------------------------------------
# 1. BASE DIRECTORY AND ENVIRONMENT
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env()
env.read_env(BASE_DIR / ".env")


# --------------------------------------------------
# 2. SECURITY SETTINGS
# --------------------------------------------------

SECRET_KEY = env("SECRET_KEY")  # use 32+ characters

DEBUG = env.bool("DEBUG", default=False)

ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])


# --------------------------------------------------
# 3. APPLICATION CONFIGURATION
# --------------------------------------------------

INSTALLED_APPS = [
    # Django apps
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",

    # Third-party apps
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "django_filters",
    "corsheaders",
    "drf_spectacular",

    # AquaLedger360 apps
    "apps.core.apps.CoreConfig",
    "apps.accounts.apps.AccountsConfig",
    "apps.parties.apps.PartiesConfig",
    "apps.catalog.apps.CatalogConfig",
    "apps.purchasing.apps.PurchasingConfig",
    "apps.inventory.apps.InventoryConfig",
    "apps.sales.apps.SalesConfig",
    "apps.dispatch.apps.DispatchConfig",
    "apps.finance.apps.FinanceConfig",
    "apps.expenses.apps.ExpensesConfig",
    "apps.audit.apps.AuditConfig",
    "apps.reports.apps.ReportsConfig",
    "channels",
    "apps.notifications.apps.NotificationsConfig",
    "apps.realtime.apps.RealtimeConfig",
]


# --------------------------------------------------
# 4. CUSTOM USER MODEL
# --------------------------------------------------

AUTH_USER_MODEL = "accounts.User"


# --------------------------------------------------
# 5. BUSINESS CONFIGURATION
# --------------------------------------------------

# Purchase orders above this total (INR) need Owner approval.
PURCHASE_APPROVAL_LIMIT = Decimal(env("PURCHASE_APPROVAL_LIMIT", default="100000"))

# Goods receiving may exceed the ordered quantity by this percentage.
RECEIPT_TOLERANCE_PERCENT = Decimal(env("RECEIPT_TOLERANCE_PERCENT", default="5"))


# --------------------------------------------------
# 6. MIDDLEWARE
# --------------------------------------------------

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",  # must be above CommonMiddleware
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.audit.middleware.AuditContextMiddleware",]


# --------------------------------------------------
# 7. URL AND TEMPLATE CONFIGURATION
# --------------------------------------------------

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


# --------------------------------------------------
# 8. DATABASE
# --------------------------------------------------

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("DB_NAME"),
        "USER": env("DB_USER"),
        "PASSWORD": env("DB_PASSWORD"),
        "HOST": env("DB_HOST", default="localhost"),
        "PORT": env("DB_PORT", default="5432"),
        "CONN_MAX_AGE": 60,
    }
}


# --------------------------------------------------
# 9. PASSWORD VALIDATION
# --------------------------------------------------

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
     "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]


# --------------------------------------------------
# 10. DJANGO REST FRAMEWORK
# --------------------------------------------------

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        
        "apps.audit.authentication.AuditedJWTAuthentication",
    ],
    # Secure by default: every endpoint needs a logged-in user unless it says otherwise.
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 20,
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": "30/min",    # protects the login endpoint from brute force
        "user": "300/min",
    },
}





# --------------------------------------------------
# 11. JWT AUTHENTICATION
# --------------------------------------------------

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
}


# --------------------------------------------------
# 12. API DOCUMENTATION
# --------------------------------------------------

SPECTACULAR_SETTINGS = {
    "TITLE": "AquaLedger360 API",
    "DESCRIPTION": "Shrimp trading and distribution management system",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
}


# --------------------------------------------------
# 13. CORS (React frontend)
# --------------------------------------------------

CORS_ALLOWED_ORIGINS = env.list("CORS_ORIGINS", default=["http://localhost:5173"])


# --------------------------------------------------
# 14. INTERNATIONALIZATION
# --------------------------------------------------

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Kolkata"  # business dates (rates, receipts) follow the local day
USE_I18N = True
USE_TZ = True


# --------------------------------------------------
# 15. STATIC FILES
# --------------------------------------------------

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"


# --------------------------------------------------
# 16. EMAIL
# --------------------------------------------------

EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"


# --------------------------------------------------
# 17. LOGGING
# --------------------------------------------------

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "standard": {"format": "{asctime} {levelname} {name} {message}", "style": "{"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "standard"},
    },
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {
        "apps": {"handlers": ["console"], "level": "INFO", "propagate": False},
    },
}


# --------------------------------------------------
# 18. PRODUCTION SECURITY (applies only when DEBUG=False)
# --------------------------------------------------

if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    X_FRAME_OPTIONS = "DENY"
    # HTTPS redirect and HSTS are added in the deployment step, behind Nginx.


# --------------------------------------------------
# 19. DEFAULT PRIMARY KEY
# --------------------------------------------------

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"



# --------------------------------------------------
# SALES CONFIGURATION
# --------------------------------------------------

# Selling below the list rate by more than this percentage needs Owner approval.
SALES_MAX_DISCOUNT_PERCENT = Decimal(env("SALES_MAX_DISCOUNT_PERCENT", default="2"))



# --------------------------------------------------
# FINANCE CONFIGURATION
# --------------------------------------------------

# Payments to farmers above this amount (INR) need Owner approval.
FARMER_PAYMENT_APPROVAL_LIMIT = Decimal(env("FARMER_PAYMENT_APPROVAL_LIMIT", default="50000"))



# --------------------------------------------------
# EXPENSE CONFIGURATION
# --------------------------------------------------

# Expenses above this amount (INR) need Owner approval.
EXPENSE_APPROVAL_LIMIT = Decimal(env("EXPENSE_APPROVAL_LIMIT", default="10000"))


# --------------------------------------------------
# REAL-TIME, CACHE AND BACKGROUND JOBS
# --------------------------------------------------

ASGI_APPLICATION = "config.asgi.application"

# Leave REDIS_URL empty in development to use the in-memory layer and inline jobs.
REDIS_URL = env("REDIS_URL", default="")

if REDIS_URL:
    CHANNEL_LAYERS = {"default": {"BACKEND": "channels_redis.core.RedisChannelLayer",
                                  "CONFIG": {"hosts": [REDIS_URL]}}}
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.redis.RedisCache",
                          "LOCATION": REDIS_URL}}
else:
    CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

CELERY_BROKER_URL = env("CELERY_BROKER_URL", default=REDIS_URL or "memory://")
CELERY_TASK_ALWAYS_EAGER = env.bool("CELERY_EAGER", default=not REDIS_URL)
CELERY_TIMEZONE = "Asia/Kolkata"
CELERY_BEAT_SCHEDULE = {
    "low-stock-check": {
        "task": "apps.notifications.tasks.check_low_stock",
        "schedule": crontab(minute="*/30")},
    "credit-limit-check": {
        "task": "apps.notifications.tasks.check_customers_over_limit",
        "schedule": crontab(hour=9, minute=0)},
    "daily-summary": {
        "task": "apps.notifications.tasks.daily_business_summary",
        "schedule": crontab(hour=20, minute=0)},
    "notification-cleanup": {
        "task": "apps.notifications.tasks.cleanup_old_notifications",
        "schedule": crontab(day_of_week="sunday", hour=3, minute=0)},
}