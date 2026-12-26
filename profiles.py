import json

from flask import abort
from marshmallow import ValidationError
from sqlalchemy.exc import DBAPIError, IntegrityError

from auth import is_admin, require_owner_or_admin
from config import db
from database import call_procedure
from schemas import activities_schema, profile_create_schema, profile_update_schema

# Error numbers raised by the CW2 stored procedures with THROW
#   50001 user not found
#   50002 invalid role
#   50003 city and country not given together
#   50004 unknown activity or invalid JSON

# Request field name -> stored procedure parameter name
UPDATE_FIELDS = {
    "username": "Username",
    "bio": "Bio",
    "photo_url": "PhotoURL",
    "date_of_birth": "DateOfBirth",
    "city": "City",
    "country": "Country",
    "units": "Units",
    "role": "RoleName",
}


def handle_db_error(error):
    """Turn a database error into the right HTTP response.

    Rolls back the failed transaction, then maps the stored procedure's
    THROW numbers and SQL Server constraint errors to 4xx responses.
    Anything unexpected is re-raised (500) without exposing details.
    """
    db.session.rollback()
    message = str(getattr(error, "orig", error))

    if "50001" in message:
        abort(404, "Profile not found")
    if "50002" in message:
        abort(400, "Invalid role")
    if "50003" in message:
        abort(400, "City and country must be given together")
    if "50004" in message:
        abort(400, "Unknown activity")
    if "UNIQUE KEY" in message or "duplicate key" in message.lower():
        abort(409, "That username or email is already in use")
    if "CHECK constraint" in message:
        abort(400, "One of the values is not allowed (check dates, units and links)")
    raise error


def validate(schema, body):
    """Validate a request body with a Marshmallow schema, or return 400."""
    try:
        return schema.load(body or {})
    except ValidationError as e:
        abort(400, str(e.messages))


def read_one(user_id, token_info):
    """GET /profiles/{user_id}"""
    # Own profile or admin only
    require_owner_or_admin(token_info, user_id)

    profile = call_procedure("usp_GetUserProfile", {"UserID": user_id}, fetch="one")
    if profile is None:
        abort(404, f"Profile {user_id} not found")

    # Make values JSON-friendly (dates -> text, decimals -> numbers)
    profile["CreatedAt"] = profile["CreatedAt"].isoformat()
    profile["TotalDistanceKm"] = float(profile["TotalDistanceKm"])
    return profile, 200


def create(body, token_info):
    """POST /profiles - create the logged-in user's profile with only a username."""
    if token_info.get("uid") is not None:
        abort(409, "You already have a profile")

    data = validate(profile_create_schema, body)

    try:
        result = call_procedure(
            "usp_CreateUser",
            {"Username": data["username"], "Email": token_info["sub"]},
            fetch="one",
        )
    except (IntegrityError, DBAPIError) as e:
        handle_db_error(e)

    return {
        "user_id": result["UserID"],
        "message": "Profile created - log in again to use it",
    }, 201


def update(user_id, body, token_info):
    """PUT /profiles/{user_id} - update any of the profile fields."""
    require_owner_or_admin(token_info, user_id)
    data = validate(profile_update_schema, body)

    if not data:
        abort(400, "Send at least one field to update")

    # Only admins can change roles
    if "role" in data and not is_admin(token_info):
        abort(403, "Only an admin can change a user's role")

    params = {"UserID": user_id}
    for field, value in data.items():
        params[UPDATE_FIELDS[field]] = value

    try:
        call_procedure("usp_UpdateUser", params)
    except (IntegrityError, DBAPIError) as e:
        handle_db_error(e)

    return read_one(user_id, token_info)


def delete(user_id, token_info):
    """DELETE /profiles/{user_id} - delete the profile and all associated data."""
    require_owner_or_admin(token_info, user_id)

    try:
        call_procedure("usp_DeleteUser", {"UserID": user_id})
    except (IntegrityError, DBAPIError) as e:
        handle_db_error(e)

    return "", 204


def read_saved_trails(user_id, token_info):
    """GET /profiles/{user_id}/saved-trails"""
    require_owner_or_admin(token_info, user_id)

    if call_procedure("usp_GetUserProfile", {"UserID": user_id}, fetch="one") is None:
        abort(404, f"Profile {user_id} not found")

    trails = call_procedure("usp_GetSavedTrails", {"UserID": user_id}, fetch="all")
    for trail in trails:
        trail["SavedAt"] = trail["SavedAt"].isoformat()

    return {"user_id": user_id, "saved_trails": trails}, 200


def update_activities(user_id, body, token_info):
    """PUT /profiles/{user_id}/activities - replace activities and skill levels."""
    require_owner_or_admin(token_info, user_id)
    data = validate(activities_schema, body)

    try:
        call_procedure(
            "usp_SetUserActivities",
            {"UserID": user_id, "Activities": json.dumps(data["activities"])},
        )
    except (IntegrityError, DBAPIError) as e:
        handle_db_error(e)

    return read_one(user_id, token_info)
