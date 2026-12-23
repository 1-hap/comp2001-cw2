from sqlalchemy import text

from config import db


def check():
    """GET /health - confirms the API itself is running."""
    return {"status": "ok"}, 200


def check_db():
    """GET /health/db - confirms the API can reach the SQL Server database."""
    try:
        db.session.execute(text("SELECT 1"))
        return {"database": "connected"}, 200
    except Exception as e:
        return {"database": "unreachable", "error": str(e.__class__.__name__)}, 503
