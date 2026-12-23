from sqlalchemy import text

from config import db


def call_procedure(name, params=None, fetch="none"):
    """Run a CW2 stored procedure with bound (parameterised) values.

    name   - procedure name without the schema, e.g. "usp_GetUserProfile"
    params - dict of parameter names to values, e.g. {"UserID": 1}
    fetch  - "none" (writes), "one" (single row) or "all" (list of rows)

    Values are never put into the SQL string itself, so user input
    cannot change the query (protects against SQL injection).
    Rows come back as plain dicts so they can be returned as JSON.
    """
    params = params or {}
    placeholders = ", ".join(f"@{key} = :{key}" for key in params)
    sql = text(f"EXEC CW2.{name} {placeholders}")

    result = db.session.execute(sql, params)

    if fetch == "one":
        row = result.mappings().first()
        db.session.commit()
        return dict(row) if row else None

    if fetch == "all":
        rows = [dict(r) for r in result.mappings().all()]
        db.session.commit()
        return rows

    db.session.commit()
    return None
