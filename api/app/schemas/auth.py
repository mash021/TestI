from pydantic import BaseModel, EmailStr


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class AzureCallbackRequest(BaseModel):
    code: str
    redirect_uri: str | None = None


class AzureLoginUrl(BaseModel):
    login_url: str


class UserOut(BaseModel):
    id: str
    email: EmailStr
    full_name: str | None = None
    is_admin: bool = False
