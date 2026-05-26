from fastapi import Depends, Header, HTTPException, status

from app.core.security import decode_token
from app.db.database import Database, get_database


async def get_db() -> Database:
    return get_database()


async def current_user(
    authorization: str | None = Header(default=None),
    db: Database = Depends(get_db),
) -> dict:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing bearer token")
    token = authorization.split(" ", 1)[1].strip()
    try:
        payload = decode_token(token, expected_type="access")
    except ValueError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(exc)) from exc
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token payload")
    user = await db.fetch_one(
        "SELECT id, email, full_name, is_admin FROM users WHERE id = $1::uuid AND is_active",
        user_id,
    )
    if not user:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User not found")
    return user
