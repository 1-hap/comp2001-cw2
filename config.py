import logging
import os
import pathlib
import secrets
import urllib.parse

import connexion
from dotenv import load_dotenv
from flask_marshmallow import Marshmallow
from flask_sqlalchemy import SQLAlchemy

basedir = pathlib.Path(__file__).parent.resolve()

# Load DB credentials from a .env file locally (never committed to Git).
# In Docker they are passed in with --env-file instead.
load_dotenv(basedir / ".env")

connex_app = connexion.App(__name__, specification_dir=basedir)
app = connex_app.app

# The server and database name are not secret, so they have defaults.
# The username and password must always come from the environment.
DB_DRIVER = os.environ.get("DB_DRIVER", "ODBC Driver 18 for SQL Server")
DB_SERVER = os.environ.get("DB_SERVER", "dist-6-505.uopnet.plymouth.ac.uk")
DB_NAME = os.environ.get("DB_NAME", "COMP2001_HWasher")
DB_USER = os.environ.get("DB_USER", "")
DB_PASSWORD = os.environ.get("DB_PASSWORD", "")

# Authentication settings
AUTH_URL = os.environ.get(
    "AUTH_URL", "https://web.socem.plymouth.ac.uk/COMP2001/auth/api/users"
)
TOKEN_EXPIRY_MINUTES = int(os.environ.get("TOKEN_EXPIRY_MINUTES", "60"))
SECRET_KEY = os.environ.get("SECRET_KEY", "")

if not SECRET_KEY:
    # Still start, but with a random key: tokens then stop working
    # whenever the container restarts, so set SECRET_KEY in real use.
    SECRET_KEY = secrets.token_hex(32)
    logging.warning("SECRET_KEY not set - using a temporary random key")

odbc_string = (
    f"DRIVER={{{DB_DRIVER}}};"
    f"SERVER={DB_SERVER};"
    f"DATABASE={DB_NAME};"
    f"UID={DB_USER};"
    f"PWD={DB_PASSWORD};"
    "Encrypt=yes;"
    "TrustServerCertificate=yes;"
    "Connection Timeout=30;"
)

app.config["SQLALCHEMY_DATABASE_URI"] = (
    "mssql+pyodbc:///?odbc_connect=" + urllib.parse.quote_plus(odbc_string)
)
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)
ma = Marshmallow(app)
