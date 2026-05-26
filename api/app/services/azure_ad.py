"""Azure AD OAuth2 helpers using MSAL.

The flow is the standard *authorization code* one:

  1. Frontend asks for the login URL (``GET /auth/azure/login-url``).
  2. User authenticates with Microsoft and Azure AD redirects back to the
     frontend with a ``code`` query parameter.
  3. Frontend posts the code to ``POST /auth/azure/callback``.
  4. We exchange the code for tokens, read the user's email / object id,
     upsert them into ``users`` and return our own JWT.

When ``USE_AZURE_AD`` is false this module is unused and the regular
email + password endpoint is the only login option.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from app.core.config import get_settings

logger = logging.getLogger(__name__)

SCOPES = ["User.Read"]


@dataclass
class AzureUser:
    oid: str
    email: str
    name: str | None


def _msal_app():
    import msal

    settings = get_settings()
    authority = f"https://login.microsoftonline.com/{settings.azure_tenant_id}"
    return msal.ConfidentialClientApplication(
        client_id=settings.azure_client_id,
        client_credential=settings.azure_client_secret,
        authority=authority,
    )


def build_login_url(state: str | None = None) -> str:
    settings = get_settings()
    app = _msal_app()
    return app.get_authorization_request_url(
        scopes=SCOPES,
        redirect_uri=settings.azure_redirect_uri,
        state=state,
    )


def exchange_code(code: str, redirect_uri: str | None = None) -> AzureUser:
    settings = get_settings()
    app = _msal_app()
    result = app.acquire_token_by_authorization_code(
        code=code,
        scopes=SCOPES,
        redirect_uri=redirect_uri or settings.azure_redirect_uri,
    )
    if "error" in result:
        raise ValueError(f"azure ad error: {result.get('error_description') or result['error']}")
    claims = result.get("id_token_claims") or {}
    email = claims.get("preferred_username") or claims.get("email")
    oid = claims.get("oid")
    if not email or not oid:
        raise ValueError("azure ad token missing required claims (oid / email)")
    return AzureUser(oid=oid, email=email, name=claims.get("name"))
