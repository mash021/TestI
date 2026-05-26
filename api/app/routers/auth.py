from fastapi import APIRouter, Depends, HTTPException, status

from app.core.config import get_settings
from app.core.deps import current_user, get_db
from app.core.rate_limit import limit_dependency, login_limiter
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    verify_password,
)
from app.db.database import Database
from app.schemas.auth import (
    AzureCallbackRequest,
    AzureLoginUrl,
    LoginRequest,
    RefreshRequest,
    TokenResponse,
    UserOut,
)
from app.services import azure_ad

router = APIRouter(prefix="/auth", tags=["auth"])


def _token_response(user_id: str, email: str | None = None) -> TokenResponse:
    settings = get_settings()
    return TokenResponse(
        access_token=create_access_token(user_id, {"email": email} if email else None),
        refresh_token=create_refresh_token(user_id),
        expires_in=settings.jwt_access_expire_minutes * 60,
    )


@router.post(
    "/login",
    response_model=TokenResponse,
    dependencies=[Depends(limit_dependency(login_limiter, scope="login"))],
)
async def login(body: LoginRequest, db: Database = Depends(get_db)) -> TokenResponse:
    user = await db.fetch_one(
        """
        SELECT id, email, hashed_password, is_active
        FROM users
        WHERE email = $1
        """,
        body.email,
    )
    if not user or not user["is_active"] or not user["hashed_password"]:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid credentials")
    if not verify_password(body.password, user["hashed_password"]):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid credentials")
    return _token_response(str(user["id"]), user["email"])


@router.post("/refresh", response_model=TokenResponse)
async def refresh(body: RefreshRequest, db: Database = Depends(get_db)) -> TokenResponse:
    try:
        payload = decode_token(body.refresh_token, expected_type="refresh")
    except ValueError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(exc)) from exc
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token payload")
    user = await db.fetch_one(
        "SELECT id, email FROM users WHERE id = $1::uuid AND is_active", user_id
    )
    if not user:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User not found")
    return _token_response(str(user["id"]), user["email"])


@router.get("/me", response_model=UserOut)
async def me(user: dict = Depends(current_user)) -> UserOut:
    return UserOut(
        id=str(user["id"]),
        email=user["email"],
        full_name=user.get("full_name"),
        is_admin=bool(user.get("is_admin", False)),
    )


@router.get("/azure/login-url", response_model=AzureLoginUrl)
async def azure_login_url() -> AzureLoginUrl:
    settings = get_settings()
    if not settings.use_azure_ad:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Azure AD is disabled")
    return AzureLoginUrl(login_url=azure_ad.build_login_url())


@router.post(
    "/azure/callback",
    response_model=TokenResponse,
    dependencies=[Depends(limit_dependency(login_limiter, scope="azure"))],
)
async def azure_callback(
    body: AzureCallbackRequest, db: Database = Depends(get_db)
) -> TokenResponse:
    settings = get_settings()
    if not settings.use_azure_ad:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Azure AD is disabled")
    try:
        az = azure_ad.exchange_code(body.code, body.redirect_uri)
    except ValueError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(exc)) from exc

    user = await db.fetch_one(
        """
        INSERT INTO users (email, full_name, azure_oid, is_active)
        VALUES ($1, $2, $3, true)
        ON CONFLICT (email) DO UPDATE
            SET azure_oid = EXCLUDED.azure_oid,
                full_name = COALESCE(EXCLUDED.full_name, users.full_name)
        RETURNING id, email
        """,
        az.email,
        az.name,
        az.oid,
    )
    return _token_response(str(user["id"]), user["email"])
