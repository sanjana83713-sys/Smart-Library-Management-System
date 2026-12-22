import os
from urllib.parse import quote_plus
from dotenv import load_dotenv

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))


class Config:
    """Application configuration loaded from environment variables."""

    SECRET_KEY = os.environ.get("SECRET_KEY") or os.urandom(32).hex()

    DB_HOST = os.environ.get("DB_HOST", "localhost")
    DB_PORT = os.environ.get("DB_PORT", "3306")
    DB_USER = os.environ.get("DB_USER", "root")
    DB_PASSWORD = os.environ.get("DB_PASSWORD", "")
    DB_NAME = os.environ.get("DB_NAME", "smart_library_db")

    _default_mysql_uri = (
        f"mysql+pymysql://{quote_plus(DB_USER)}:{quote_plus(DB_PASSWORD)}"
        f"@{DB_HOST}:{DB_PORT}/{DB_NAME}?charset=utf8mb4"
    )
    USE_MYSQL = os.environ.get("USE_MYSQL", "").lower() in ("1", "true", "yes")
    _sqlite_fallback_uri = f"sqlite:///{os.path.join(BASE_DIR, 'smart_library.db')}"

    if os.environ.get("DATABASE_URL"):
        SQLALCHEMY_DATABASE_URI = os.environ["DATABASE_URL"]
    elif USE_MYSQL or DB_PASSWORD:
        SQLALCHEMY_DATABASE_URI = _default_mysql_uri
    else:
        SQLALCHEMY_DATABASE_URI = _sqlite_fallback_uri

    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = (
        {"pool_pre_ping": True, "pool_recycle": 280}
        if SQLALCHEMY_DATABASE_URI.startswith("mysql")
        else {}
    )

    LOAN_DAYS = int(os.environ.get("LOAN_DAYS", "14"))
    FINE_PER_DAY = int(os.environ.get("FINE_PER_DAY", "5"))
    WTF_CSRF_TIME_LIMIT = 3600


class TestConfig(Config):
    """Testing configuration using an isolated in-memory database."""

    TESTING = True
    WTF_CSRF_ENABLED = False
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SQLALCHEMY_ENGINE_OPTIONS = {}
