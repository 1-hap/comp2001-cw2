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
# Check for them with e.g.  if "50001" in str(e.orig) or "User not found" in str(e)


# ---------------------------------------------------------------------------
# WORKED EXAMPLE - read one profile. Use this as the pattern for the others.
# ---------------------------------------------------------------------------
def read_one(user_id, token_info):
    """GET /profiles/{user_id}"""
    # 1. Access control: own profile or admin only
    require_owner_or_admin(token_info, user_id)

    # 2. Call the stored procedure (values are bound, never pasted into SQL)
    profile = call_procedure("usp_GetUserProfile", {"UserID": user_id}, fetch="one")

    # 3. Handle "not found"
    if profile is None:
        abort(404, f"Profile {user_id} not found")

    # 4. Make values JSON-friendly (dates -> text, decimals -> numbers)
    profile["CreatedAt"] = profile["CreatedAt"].isoformat()
    profile["TotalDistanceKm"] = float(profile["TotalDistanceKm"])

    return profile, 200


# ---------------------------------------------------------------------------
# YOUR TURN - write these. Each docstring says what it must do.
# ---------------------------------------------------------------------------
def create(body, token_info):
    """POST /profiles - create the logged-in user's profile with only a username.

    Steps:
    - If token_info["uid"] is not None, they already have a profile -> abort(409, ...)
    - Validate the body: data = profile_create_schema.load(body)
      (catch ValidationError as e -> abort(400, str(e.messages)))
    - Call usp_CreateUser with Username and Email (email is token_info["sub"]),
      fetch="one" - it returns {"UserID": new id}. Role defaults to Member.
    - Catch IntegrityError (username or email already used):
      db.session.rollback() then abort(409, ...)
    - Return {"user_id": ..., "message": "Profile created - log in again to use it"}, 201
    """
    raise NotImplementedError


def update(user_id, body, token_info):
    """PUT /profiles/{user_id} - update any of: username, bio, photo_url,
    date_of_birth, city + country (together), units, role (admin only).

    Steps:
    - require_owner_or_admin(token_info, user_id)
    - Validate: data = profile_update_schema.load(body)  (ValidationError -> 400)
    - If "role" is in data and the caller is not an admin -> abort(403, ...)
    - Build the procedure parameters from whatever was sent, mapping names:
        username -> Username, bio -> Bio, photo_url -> PhotoURL,
        date_of_birth -> DateOfBirth, city -> City, country -> Country,
        units -> Units, role -> RoleName
    - Call usp_UpdateUser with UserID plus those parameters
    - Catch IntegrityError (username taken) -> rollback, 409
    - Catch DBAPIError: rollback, then 404 for error 50001,
      400 for 50002 / 50003 or a broken constraint (e.g. date of birth in the future)
    - Return the updated profile (you can reuse read_one), 200
    """
    raise NotImplementedError


def delete(user_id, token_info):
    """DELETE /profiles/{user_id} - delete the profile and all associated data.

    Steps:
    - require_owner_or_admin(token_info, user_id)
    - Call usp_DeleteUser with UserID
    - Catch DBAPIError for error 50001 -> rollback, 404
    - Return "", 204
    """
    raise NotImplementedError


def read_saved_trails(user_id, token_info):
    """GET /profiles/{user_id}/saved-trails

    Steps:
    - require_owner_or_admin(token_info, user_id)
    - Check the profile exists (usp_GetUserProfile) -> 404 if not
    - Call usp_GetSavedTrails with fetch="all"
    - Convert each SavedAt to .isoformat()
    - Return {"user_id": user_id, "saved_trails": [...]}, 200
    """
    raise NotImplementedError


def update_activities(user_id, body, token_info):
    """PUT /profiles/{user_id}/activities - replace activities and skill levels.

    Body example: {"activities": [{"name": "Hiking", "skill_level": "Advanced"}]}

    Steps:
    - require_owner_or_admin(token_info, user_id)
    - Validate: data = activities_schema.load(body)  (ValidationError -> 400)
    - Turn the list into JSON text: json.dumps(data["activities"])
    - Call usp_SetUserActivities with UserID and Activities
    - Catch DBAPIError: rollback, then 404 for 50001, 400 for 50004
    - Return the updated profile (reuse read_one), 200
    """
    raise NotImplementedError
