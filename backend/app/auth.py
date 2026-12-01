"""Descope session validation.

The frontend sends the Descope session JWT as `Authorization: Bearer <token>`.
We verify its signature against the project's public JWKS, so the backend never
trusts a user id sent in the request body.
"""
import jwt
from fastapi import Depends, Header, HTTPException
from jwt import PyJWKClient

from .config import DESCOPE_BASE_URL, DESCOPE_PROJECT_ID
from .db import SessionLocal, User, now

_jwks_client: PyJWKClient | None = None


def _jwks() -> PyJWKClient:
    global _jwks_client
    if _jwks_client is None:
        if not DESCOPE_PROJECT_ID:
            raise HTTPException(500, "DESCOPE_PROJECT_ID is not configured")
        _jwks_client = PyJWKClient(
            f"{DESCOPE_BASE_URL}/v2/keys/{DESCOPE_PROJECT_ID}",
            cache_keys=True,
            headers={"User-Agent": "Sahakarya/1.0"})
    return _jwks_client


def verify_session_token(token: str) -> dict:
    try:
        key = _jwks().get_signing_key_from_jwt(token)
        claims = jwt.decode(token, key.key, algorithms=["RS256"],
                            options={"verify_aud": False}, leeway=10)
    except jwt.PyJWTError as e:
        raise HTTPException(401, f"Invalid session: {e}")
    iss = str(claims.get("iss", ""))
    if DESCOPE_PROJECT_ID and not iss.endswith(DESCOPE_PROJECT_ID):
        raise HTTPException(401, "Session token issued for a different project")
    return claims


class CurrentUser:
    def __init__(self, user_id: str, email: str | None, name: str | None):
        self.id, self.email, self.name = user_id, email, name


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def current_user(authorization: str = Header(default=""), db=Depends(get_db)) -> CurrentUser:
    if not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Missing bearer token")
    claims = verify_session_token(authorization.split(" ", 1)[1].strip())
    uid = claims["sub"]
    email = claims.get("email")
    name = claims.get("name")
    user = db.get(User, uid)
    if user is None:
        user = User(id=uid, email=email, name=name)
        db.add(user)
    else:
        user.last_seen = now()
        if email:
            user.email = email
        if name:
            user.name = name
    db.commit()
    return CurrentUser(uid, user.email, user.name)
