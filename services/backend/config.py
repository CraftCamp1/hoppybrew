"""
Simple Environment Configuration for HoppyBrew
Handles loading and validation of environment variables
"""

from logger_config import (
    DEFAULT_LOG_FILE,
    DEFAULT_LOG_LEVEL,
    get_logger,
    resolve_log_level,
)
import logging
import os
from typing import Optional, List
from pathlib import Path
from urllib.parse import quote
from dotenv import load_dotenv

# Load environment variables from .env file if it exists. Before the first
# get_logger(), so LOG_LEVEL and LOG_FILE from .env reach the logger (#620);
# logger_config also loads .env itself, for code that logs before this runs.
load_dotenv()

logger = get_logger(__name__)

# The built-in placeholder secret. Public in the repo, so it must never sign
# real tokens — startup fails fast if it's still in use with auth enabled (#214).
#: Values of API_DOCS: who may read /docs, /redoc and /openapi.json.
API_DOCS_MODES = ("signed-in", "public", "off")

DEFAULT_SECRET_KEY = "dev-secret-key-change-in-production-must-be-32-chars-minimum"


# Placeholder values from example files, which must never act as secrets.
# Earlier example files shipped values such as ``change-me-please`` for the
# admin password: anybody who copied the file unedited had a password everybody
# can read in the repository. The current examples leave every secret blank;
# this list is what older copies may still contain. The admin step never seeds
# or resets an account with one (modules/admin_account.py). Settings refuses to
# start on a placeholder SECRET_KEY (release phase 4): the key signs every
# sign-in token, so a published one lets anybody mint an admin token. A
# placeholder DATABASE_PASSWORD only warns, so an existing install keeps
# starting after an upgrade.
_PLACEHOLDERS = frozenset(
    value.casefold()
    for value in (
        # .env.example before release phase 3
        "change-me-please",
        "CHANGE_ME_TO_A_STRONG_PASSWORD",
        "CHANGE_ME_TO_A_RANDOM_48_BYTE_SECRET",
        # the former .env.preview.example (removed in release prep)
        "replace-me",
        "replace-me-with-48-random-chars-minimum-32",
        # services/backend/.env.example and .env.production.example
        "your_database_password",
        "your_super_secret_jwt_key_change_this_in_production",
        "<CHANGE_ME_GENERATE_RANDOM_32_CHAR_STRING>",
        "<CHANGE_ME_STRONG_DATABASE_PASSWORD>",
        # documents/AUTHENTICATION.md
        "your-secret-key-at-least-32-characters-long",
        # generic ones people type when told to "set something"
        "change-me",
        "changeme",
        "change_me",
        "password",
        "admin",
    )
)


#: The project's own public recipe collection, https://github.com/hoppybrew/recipes.
DEFAULT_SHARED_RECIPES_URL = "https://hoppybrew.github.io/recipes/"


def is_placeholder(value: Optional[str]) -> bool:
    """Is ``value`` a known example placeholder (case-insensitive)?"""
    if not value:
        return False
    return value.strip().casefold() in _PLACEHOLDERS


# Default sign-in lifetime: 7 days, in minutes.
DEFAULT_ACCESS_TOKEN_EXPIRE_MINUTES = 7 * 24 * 60


def _env_flag(name: str) -> bool:
    """True when the env var says yes (true/1/yes/on, any case)."""
    return os.getenv(name, "").strip().lower() in ("1", "true", "yes", "on")


class Settings:
    """Application settings from environment variables"""

    def __init__(self):
        # Security
        # Blank counts as unset (the example file leaves it blank), so a blank
        # SECRET_KEY meets the refusal below rather than the length check.
        self.SECRET_KEY: str = os.getenv("SECRET_KEY") or DEFAULT_SECRET_KEY
        self.ALGORITHM: str = os.getenv("ALGORITHM", "HS256")
        # How long a sign-in lasts. There is no refresh token, so this is the
        # whole session: at 30 minutes the app asked for the password again in
        # the middle of a brew day. 7 days matches the Cloudflare Access session
        # in front of the app. A deactivated account is still shut out at once,
        # because every request re-reads ``is_active`` from the database.
        self.ACCESS_TOKEN_EXPIRE_MINUTES: int = int(
            os.getenv(
                "ACCESS_TOKEN_EXPIRE_MINUTES",
                str(DEFAULT_ACCESS_TOKEN_EXPIRE_MINUTES),
            )
        )
        # The browser's session cookie (#614) carries the same token and lives
        # exactly as long. Its Secure flag: "auto" (default) sets it when the
        # sign-in came from an https page (the Origin header) and leaves it off
        # for a plain-http one -- the LAN port and `nuxt dev` -- because a
        # browser will not store a Secure cookie for a plain-http page, so the
        # sign-in would seem to work and then bounce back to the login page.
        # "true" always sets it, "false" never does.
        self.AUTH_COOKIE_SECURE: str = (
            os.getenv("AUTH_COOKIE_SECURE", "auto").strip().lower()
        )

        # Initial admin user (modules/admin_account.py). With
        # HOPPYBREW_ADMIN_PASSWORD set, it is seeded on startup if no admin
        # exists. Left blank on a brand-new install (empty users table), the
        # admin gets a random password, shown once in the container output.
        # There is no fixed default password, and an install that already has
        # users is never touched.
        self.ADMIN_USERNAME: str = os.getenv("HOPPYBREW_ADMIN_USERNAME", "admin")
        self.ADMIN_EMAIL: str = os.getenv("HOPPYBREW_ADMIN_EMAIL", "admin@example.com")
        self.ADMIN_PASSWORD: str = os.getenv("HOPPYBREW_ADMIN_PASSWORD", "")
        # Recovery flag: when true, force the configured admin's password/role
        # from env on startup (the seed otherwise never touches an existing
        # admin). Set true once to recover, then unset.
        self.ADMIN_RESET: bool = (
            os.getenv("HOPPYBREW_ADMIN_RESET", "false").lower() == "true"
        )

        # Auth enforcement: require a valid token on all but public endpoints.
        # Disabled automatically under TESTING so the existing suite still runs.
        self.AUTH_ENABLED: bool = os.getenv("AUTH_ENABLED", "true").lower() == "true"

        # Rate limiting (slowapi). A generous global default plus a strict limit
        # on /auth/* to blunt credential brute-forcing. Disabled under TESTING.
        self.RATE_LIMIT_ENABLED: bool = (
            os.getenv("RATE_LIMIT_ENABLED", "true").lower() == "true"
        )
        self.RATE_LIMIT_DEFAULT: str = os.getenv("RATE_LIMIT_DEFAULT", "300/minute")
        self.RATE_LIMIT_AUTH: str = os.getenv("RATE_LIMIT_AUTH", "10/minute")
        # Device ingest (/api/ingest/*): the one path reachable without a JWT,
        # so it gets its own cap. 30/minute is 30x the fastest interval an
        # iSpindel can be configured for and still far too slow to be useful to
        # anybody probing the endpoint. Read with a default, like every other
        # setting here, so no deployment needs a new environment variable.
        self.RATE_LIMIT_DEVICE_INGEST: str = os.getenv(
            "RATE_LIMIT_DEVICE_INGEST", "30/minute"
        )

        # Sign-in brute-force protection (#574, modules/login_throttle.py).
        # Failed password checks are counted per client IP and per account
        # over a sliding window; past the limit the endpoint answers 429 with
        # Retry-After until the oldest failure leaves the window. A correct
        # password clears both counters. Off under TESTING (tests switch it on
        # themselves) and when LOGIN_THROTTLE_ENABLED=false.
        self.LOGIN_THROTTLE_ENABLED: bool = (
            os.getenv("LOGIN_THROTTLE_ENABLED", "true").lower() == "true"
        )
        self.LOGIN_MAX_FAILURES_PER_IP: int = int(
            os.getenv("LOGIN_MAX_FAILURES_PER_IP", "10")
        )
        self.LOGIN_MAX_FAILURES_PER_ACCOUNT: int = int(
            os.getenv("LOGIN_MAX_FAILURES_PER_ACCOUNT", "5")
        )
        self.LOGIN_FAILURE_WINDOW_SECONDS: int = int(
            os.getenv("LOGIN_FAILURE_WINDOW_SECONDS", str(15 * 60))
        )

        # Reverse proxies whose forwarding headers are believed (#574,
        # utils/client_ip.py): CF-Connecting-IP, X-Forwarded-For,
        # X-Forwarded-Proto and CF-Visitor are read only when the TCP peer is
        # in one of these networks; from anybody else they are ignored, because
        # anybody can send them. Comma-separated addresses or CIDR networks.
        # The default is loopback plus Docker's default bridge pool. Add the
        # address your proxy connects from (a host-networked proxy on the
        # Docker host arrives as that host's LAN address).
        self.TRUSTED_PROXIES: str = os.getenv(
            "TRUSTED_PROXIES", "127.0.0.0/8,::1,172.16.0.0/12"
        )

        # Content-Security-Policy (#574, utils/security_headers.py):
        # "report-only" (default) sends Content-Security-Policy-Report-Only,
        # so a violation is reported to /api/csp-report and logged but nothing
        # is blocked; "enforce" sends Content-Security-Policy; "off" sends
        # neither. The other security headers are sent in every mode.
        self.CSP_MODE: str = os.getenv("CSP_MODE", "report-only").strip().lower()
        # Strict-Transport-Security max-age, in seconds, sent only on a request
        # that arrived over HTTPS. 0 turns the header off.
        self.HSTS_MAX_AGE: int = int(os.getenv("HSTS_MAX_AGE", str(365 * 24 * 3600)))

        # Database Configuration
        self.DATABASE_URL_OVERRIDE: Optional[str] = os.getenv("DATABASE_URL")
        self.DATABASE_USER: str = os.getenv("DATABASE_USER", "postgres")
        # No weak fallback — compose guards this with ${DATABASE_PASSWORD:?};
        # _validate_settings raises if it's unset outside tests (#214).
        self.DATABASE_PASSWORD: str = os.getenv("DATABASE_PASSWORD", "")
        self.DATABASE_HOST: str = os.getenv("DATABASE_HOST", "localhost")
        self.DATABASE_PORT: int = int(os.getenv("DATABASE_PORT", "5432"))
        self.DATABASE_NAME: str = os.getenv("DATABASE_NAME", "hoppybrew_db")

        # Test Database
        self.TEST_DATABASE_URL: str = os.getenv(
            "TEST_DATABASE_URL", "sqlite:///:memory:"
        )

        # The listen address and port are uvicorn's command line (Dockerfile
        # CMD, start_backend.sh), not settings: API_HOST, API_PORT, API_RELOAD
        # and API_LOG_LEVEL were read here and never used (release phase 3).

        # CORS Configuration
        cors_origins_str = os.getenv(
            "CORS_ORIGINS", "http://localhost:3000,http://localhost:5173"
        )
        self.CORS_ORIGINS: List[str] = [
            origin.strip() for origin in cors_origins_str.split(",")
        ]
        self.CORS_ALLOW_CREDENTIALS: bool = (
            os.getenv("CORS_ALLOW_CREDENTIALS", "true").lower() == "true"
        )
        self.CORS_ALLOW_METHODS: List[str] = ["*"]
        self.CORS_ALLOW_HEADERS: List[str] = ["*"]

        # File Upload Configuration, in bytes. Enforced while the file is
        # read, in chunks, by utils/upload_limits.py: past its cap is a 413.
        # MAX_UPLOAD_SIZE: recipe and order attachments (photos, PDFs).
        self.MAX_UPLOAD_SIZE: int = int(
            os.getenv("MAX_UPLOAD_SIZE", str(20 * 1024 * 1024))
        )  # 20 MB
        # MAX_XML_UPLOAD_SIZE: the BeerXML and references imports. A BeerXML
        # recipe is ~12 KB, so 10 MB holds several hundred.
        self.MAX_XML_UPLOAD_SIZE: int = int(
            os.getenv("MAX_XML_UPLOAD_SIZE", str(10 * 1024 * 1024))
        )  # 10 MB
        # MAX_BREWFATHER_UPLOAD_SIZE: the Brewfather "Export all" JSON. Every
        # batch carries a full recipe snapshot (tens of KB), so a few hundred
        # batches plus their recipes and inventory fit in 20 MB.
        self.MAX_BREWFATHER_UPLOAD_SIZE: int = int(
            os.getenv("MAX_BREWFATHER_UPLOAD_SIZE", str(20 * 1024 * 1024))
        )  # 20 MB
        # MAX_SUPPLIER_IMPORT_SIZE / MAX_SUPPLIER_IMPORT_ROWS: the supplier
        # product CSV and JSON imports. A scraped supplier catalogue is ~300
        # rows and ~90 KB, so 5 MB and 10,000 products are far past any real
        # file while bounding the per-row upsert work.
        self.MAX_SUPPLIER_IMPORT_SIZE: int = int(
            os.getenv("MAX_SUPPLIER_IMPORT_SIZE", str(5 * 1024 * 1024))
        )  # 5 MB
        self.MAX_SUPPLIER_IMPORT_ROWS: int = int(
            os.getenv("MAX_SUPPLIER_IMPORT_ROWS", "10000")
        )
        # MAX_JSON_BODY_SIZE: every request body that is not a multipart
        # upload (JSON, the login form) (#554). The largest the app sends is
        # a recipe PUT: ~55 KB for 58 ingredients and ~105 KB for an absurd
        # 114, each with a note. 1 MB is ten times that.
        self.MAX_JSON_BODY_SIZE: int = int(
            os.getenv("MAX_JSON_BODY_SIZE", str(1 * 1024 * 1024))
        )  # 1 MB
        # MAX_BULK_IMPORT_JSON_SIZE: the two JSON bulk imports, beer styles
        # and ingredient substitutes. The whole BJCP 2021 guideline (108
        # styles with all their text) is 332 KB, so 10 MB is far past it.
        self.MAX_BULK_IMPORT_JSON_SIZE: int = int(
            os.getenv("MAX_BULK_IMPORT_JSON_SIZE", str(10 * 1024 * 1024))
        )  # 10 MB
        # MAX_JOURNAL_STORAGE_PER_USER: the photos of one person's Tasting
        # Journal together. They are shrunk to well under 1 MB each, so 1 GB is
        # more than a thousand.
        self.MAX_JOURNAL_STORAGE_PER_USER: int = int(
            os.getenv("MAX_JOURNAL_STORAGE_PER_USER", str(1024 * 1024 * 1024))
        )  # 1 GB
        self.UPLOAD_DIR: str = os.getenv("UPLOAD_DIR", "./uploads")

        # LibreTranslate (self-hosted) — optional description translation for
        # supplier products. URL unset disables translation entirely.
        self.LIBRETRANSLATE_URL: Optional[str] = os.getenv("LIBRETRANSLATE_URL")
        self.AUTO_TRANSLATE_DESCRIPTIONS: bool = (
            os.getenv("AUTO_TRANSLATE_DESCRIPTIONS", "false").lower()
            in ("1", "true", "yes", "on")
        )

        # Home Assistant REST sensors (``/homeassistant/*``). Off by default:
        # an install that never asked for them does not serve them, and they
        # stay out of the OpenAPI document. ``HOPPYBREW_HOME_ASSISTANT=true``
        # turns them on (read at startup for the schema, per request for the
        # answer).
        self.HOME_ASSISTANT_ENABLED: bool = _env_flag("HOPPYBREW_HOME_ASSISTANT")

        # The server's root address as a device on the network sees it, e.g.
        # ``http://192.0.2.10:8000``. Optional. Set, the one-time device token
        # response carries the full ingest URL built from it, so the token
        # sheet shows an address a device can use even when the page was
        # opened through a public hostname behind a sign-in proxy. Unset, the
        # sheet builds the URL from the address the page was opened at.
        self.DEVICE_INGEST_BASE_URL: Optional[str] = (
            os.getenv("DEVICE_INGEST_BASE_URL", "").strip().rstrip("/") or None
        )

        # Where the Shared Recipes page reads its recipes: a public address
        # that serves ``index.json`` and ``recipes/<slug>.json``. https only.
        # Read when somebody opens the page (or the chart or "Find by taste"
        # on the Styles page) and at no other time. Set but empty, the feature
        # is off and nothing is ever fetched.
        # See modules/shared_recipes.py.
        self.SHARED_RECIPES_URL: str = os.getenv(
            "HOPPYBREW_SHARED_RECIPES_URL", DEFAULT_SHARED_RECIPES_URL
        ).strip()

        # The AI chat's key, for an operator who does not want it in the
        # database. It wins over a key saved in the app, and is used only for
        # the provider (``mistral``, ``anthropic``, ``openai``) or the address that
        # AI_KEY_FOR names, so changing the address in the app cannot send it
        # somewhere else. The chat itself is switched on in the app, by an
        # admin; these alone do nothing. See modules/ai_chat/settings.py.
        self.AI_KEY: Optional[str] = os.getenv("HOPPYBREW_AI_KEY", "").strip() or None
        self.AI_KEY_FOR: Optional[str] = (
            os.getenv("HOPPYBREW_AI_KEY_FOR", "").strip() or None
        )

        # Logging. The level logger_config applies to the root logger: a
        # level name, any case; an unknown one means INFO (#620).
        self.LOG_LEVEL: str = logging.getLevelName(
            resolve_log_level(os.getenv("LOG_LEVEL", DEFAULT_LOG_LEVEL))[0]
        )
        # The file logger_config writes to and the Activity Log reads (#236).
        self.LOG_FILE: str = os.getenv("LOG_FILE", DEFAULT_LOG_FILE)

        # Production Security. PRODUCTION=true turns the API docs off
        # (whatever API_DOCS says). The session cookie's Secure flag
        # (AUTH_COOKIE_SECURE) and HSTS (HSTS_MAX_AGE) have their own settings
        # and do not read it.
        self.PRODUCTION: bool = os.getenv(
            "PRODUCTION", "false").lower() == "true"
        # The interactive API docs (/docs, /redoc, /openapi.json):
        # "signed-in" (default) serves them to a signed-in browser only,
        # "public" to anybody who can reach the app (the behaviour before
        # 2.1.0), "off" not at all. Signed-in rather than off by default, so a
        # developer or an integrator can still read them in their own install.
        self.API_DOCS: str = os.getenv("API_DOCS", "signed-in").strip().lower()
        # SSL_REDIRECT, SMTP_*, HOMEBREWING_API_KEY, WEATHER_API_KEY and
        # BACKUP_* were read here and never used by anything; they are gone so
        # .env.example documents only knobs that do something (release phase 3).
        # Notifications go through ntfy (Settings -> Notifications), not SMTP.

        # Redis Configuration
        self.REDIS_URL: str = os.getenv(
            "REDIS_URL", "redis://localhost:6379/0")
        # Opt-in: only use Redis (shared cache + durable rate-limit storage)
        # when explicitly enabled AND reachable. Off by default so the app keeps
        # using in-process fallbacks — no behaviour change until Redis is run.
        self.REDIS_ENABLED: bool = (
            os.getenv("REDIS_ENABLED", "false").lower() == "true"
        )

        # Validate configuration
        self._validate_settings()

        # Ensure required directories exist
        self.ensure_directories()

    def _validate_settings(self):
        """Fail fast on insecure defaults (skipped under TESTING)."""
        testing = os.getenv("TESTING") == "1"
        if self.AUTH_ENABLED and not testing and self.SECRET_KEY == DEFAULT_SECRET_KEY:
            raise ValueError(
                "SECRET_KEY is the built-in default and auth is enabled — anyone "
                "could forge admin tokens. Set a real SECRET_KEY in .env "
                '(python -c "import secrets; print(secrets.token_urlsafe(48))").'
            )
        if not testing and is_placeholder(self.SECRET_KEY):
            # Also with auth off: AUTH_ENABLED=false is a development switch,
            # and turning it back on must not start signing tokens with a key
            # anybody can read in the repository. The value is not echoed.
            raise ValueError(
                "SECRET_KEY is a placeholder from an example file, which anybody "
                "can read in the repository, so anyone could forge admin tokens. "
                "Set a random SECRET_KEY in .env "
                '(python -c "import secrets; print(secrets.token_urlsafe(48))").'
            )
        if len(self.SECRET_KEY) < 32:
            raise ValueError("SECRET_KEY must be at least 32 characters long")
        if "*" in self.CORS_ORIGINS and self.CORS_ALLOW_CREDENTIALS:
            # Starlette echoes any origin for "*" once credentials are on, so
            # every site could make credentialed, CSRF-headered requests with
            # the browser's session cookie (#614).
            raise ValueError(
                "CORS_ORIGINS contains '*' while CORS_ALLOW_CREDENTIALS is true: "
                "any website could use a signed-in visitor's session. List the "
                "origins instead (the app itself is same-origin and needs none)."
            )
        if self.API_DOCS not in API_DOCS_MODES:
            raise ValueError(
                "API_DOCS must be signed-in, public or off, not "
                f"{self.API_DOCS!r}."
            )
        if self.AUTH_COOKIE_SECURE not in ("auto", "true", "false"):
            raise ValueError(
                "AUTH_COOKIE_SECURE must be auto, true or false, not "
                f"{self.AUTH_COOKIE_SECURE!r}."
            )
        if not testing and not self.DATABASE_PASSWORD:
            raise ValueError(
                "DATABASE_PASSWORD is not set. Provide it in .env (compose also "
                "enforces this via ${DATABASE_PASSWORD:?})."
            )
        # A database password copied unedited from an old example file:
        # public, so warn loudly. Not a refusal -- an existing install must
        # keep starting after an upgrade; the operator rotates it in their own
        # time.
        if is_placeholder(self.DATABASE_PASSWORD):
            logger.warning(
                "DATABASE_PASSWORD is a placeholder from an example file, which "
                "anybody can read in the repository. Replace it with a random "
                "value (python -c \"import secrets; print(secrets.token_urlsafe(48))\")."
            )

    @property
    def DATABASE_URL(self) -> str:
        """Construct database URL from individual components"""
        if os.getenv("TESTING") == "1":
            return self.TEST_DATABASE_URL
        # Check for explicit DATABASE_URL override (for SQLite)
        if self.DATABASE_URL_OVERRIDE:
            return self.DATABASE_URL_OVERRIDE
        # Percent-encode the user and password: a "/", "@", ":" or "#" in a
        # generated password would otherwise end the field early. Letters,
        # digits and "-._~" are left alone, so such a password gives exactly
        # the URL it always did. SQLAlchemy decodes them again (make_url).
        user = quote(self.DATABASE_USER, safe="")
        password = quote(self.DATABASE_PASSWORD, safe="")
        return (
            f"postgresql+psycopg://{user}:{password}"
            f"@{self.DATABASE_HOST}:{self.DATABASE_PORT}/{self.DATABASE_NAME}"
        )

    @property
    def api_docs_mode(self) -> str:
        """``off``, ``signed-in`` or ``public``: API_DOCS, with PRODUCTION forcing off."""
        return "off" if self.PRODUCTION else self.API_DOCS

    @property
    def is_production(self) -> bool:
        """Check if running in production mode"""
        return self.PRODUCTION

    @property
    def cors_origins_list(self) -> List[str]:
        """Get CORS origins as a list"""
        return self.CORS_ORIGINS

    def ensure_directories(self):
        """Create necessary directories if they don't exist"""
        try:
            Path(self.UPLOAD_DIR).mkdir(parents=True, exist_ok=True)
            Path(self.LOG_FILE).parent.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            logger.warning(f"Could not create directories: {e}")


# Global settings instance
settings = Settings()

# Security warning for development
if not settings.is_production and settings.SECRET_KEY == DEFAULT_SECRET_KEY:
    import warnings

    warnings.warn(
        "Using default SECRET_KEY in development mode. "
        "Change this in .env file for production!",
        UserWarning,
    )
