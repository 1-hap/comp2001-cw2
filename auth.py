import datetime

import jwt
import requests
from connexion.exceptions import OAuthProblem
from flask import abort

import config
from database import call_procedure


def verify_with_authenticator(email, password):
    """Ask the university Authenticator API whether the email/password are valid.

    The service returns a JSON list such as ["Verified", "True"].
    Returns True only if the credentials were verified.
    """
    try:
        response = requests.post(
            config.AUTH_URL,
            json={"email": email, "password": password},
            timeout=10,
        )
    except requests.RequestException:
        abort(503, "Authenticator API is unavailable")

    if response.status_code != 200:
        return False

    try:
        data = response.json()
    except ValueError:
        return False

    if isinstance(data, list) and len(data) >= 2:
        return str(data[1]).lower() == "true"
    if isinstance(data, dict):
        return str(data.get("verified", "")).lower() == "true"
    return False


def create_token(email, user_id, role):
    """Create a signed JWT that the client sends with later requests."""
    now = datetime.datetime.now(datetime.timezone.utc)
    payload = {
        "sub": email,
        "uid": user_id,
        "role": role,
        "iat": now,
        "exp": now + datetime.timedelta(minutes=config.TOKEN_EXPIRY_MINUTES),
    }
    return jwt.encode(payload, config.SECRET_KEY, algorithm="HS256")


def login(body):
    """POST /login - check credentials with the Authenticator API and issue a token."""
    email = body.get("email", "").strip().lower()
    password = body.get("password", "")

    if not email or not password:
        abort(400, "Email and password are required")

    if not verify_with_authenticator(email, password):
        # Same message for wrong email or wrong password (no account enumeration)
        abort(401, "Invalid email or password")

    # The user may be verified but not have a profile yet (uid is then None)
    user = call_procedure("usp_GetUserByEmail", {"Email": email}, fetch="one")
    user_id = user["UserID"] if user else None
    role = user["Role"] if user else "Member"

    return {
        "token": create_token(email, user_id, role),
        "user_id": user_id,
        "role": role,
        "expires_in_minutes": config.TOKEN_EXPIRY_MINUTES,
    }, 200


def decode_token(token):
    """Used by Connexion on every protected endpoint (x-bearerInfoFunc in swagger.yml).

    Returns the token's claims, which Connexion passes to the endpoint as `token_info`.
    """
    try:
        return jwt.decode(token, config.SECRET_KEY, algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        raise OAuthProblem("Token has expired - log in again")
    except jwt.InvalidTokenError:
        raise OAuthProblem("Invalid token")


def is_admin(token_info):
    return token_info.get("role") == "Admin"


def require_owner_or_admin(token_info, user_id):
    """Stop the request with 403 unless the caller owns this profile or is an admin.

    Prevents one user reading or changing another user's profile
    (OWASP A01: Broken Access Control).
    """
    if not is_admin(token_info) and token_info.get("uid") != user_id:
        abort(403, "You do not have permission to access this profile")
