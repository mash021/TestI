from fastapi import APIRouter, Depends, HTTPException, status

from app.core.config import get_settings
from app.core.deps import current_user, get_db
from app.core.security import create_access_token, verify_password
from app.db.database import Database
from app.schemas.auth import (
    AzureCallbackRequest,
    AzureLoginUrl,
    LoginRequest,
    TokenResponse,
    UserOut,
)
from app.services import azure_ad

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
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
    token = create_access_token(str(user["id"]), {"email": user["email"]})
    return TokenResponse(access_token=token)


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


@router.post("/azure/callback", response_model=TokenResponse)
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
    token = create_access_token(str(user["id"]), {"email": user["email"]})
    return TokenResponse(access_token=token)
