import os
from urllib.parse import quote_plus
from dotenv import load_dotenv
from sqlalchemy import create_engine

# .env lives one level up (project root, next to docker-compose.yaml)
load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), '..', '.env'))

DB_CONFIG = {
    "host":     os.getenv("DB_HOST",        "localhost"),
    "port":     int(os.getenv("DB_PORT",    "5432")),
    "dbname":   os.getenv("DATABASE_NAME",  "postgres_air"),
    "user":     os.getenv("DATABASE_USER",  "root"),
    "password": os.getenv("DATABASE_PASS",  "p@ssw0rd"),
}

SOURCE_SCHEMA = "postgres_air"
TARGET_SCHEMA = "postgres_air_dwh"


def get_engine():
    c = DB_CONFIG
    # quote_plus encodes special chars (e.g. '@' in password) so the URL is valid
    password = quote_plus(c['password'])
    return create_engine(
        f"postgresql+psycopg2://{c['user']}:{password}@{c['host']}:{c['port']}/{c['dbname']}"
    )
