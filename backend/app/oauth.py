"""Google OAuth flow (authorization code + PKCE) for 'Sign in with Google'."""

import os
from typing import Optional

from google_auth_oauthlib.flow import Flow

from app.config import (CREDENTIALS_FILE, GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, REDIRECT_URI,
                        SCOPES)

if REDIRECT_URI.startswith("http://"):
    # oauthlib refuses plain-http callbacks; allowed only for local development.
    os.environ["OAUTHLIB_INSECURE_TRANSPORT"] = "1"
# Google may return the granted scopes in a different order or with extras.
os.environ["OAUTHLIB_RELAX_TOKEN_SCOPE"] = "1"


def gmail_login_available() -> bool:
    return bool(GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET) or CREDENTIALS_FILE.exists()


def create_oauth_flow(
    state: Optional[str] = None,
    code_verifier: Optional[str] = None,
    autogenerate_code_verifier: bool = True,
) -> Flow:
    """Build the OAuth flow from GOOGLE_CLIENT_ID/SECRET, or from credentials.json."""
    kwargs = dict(scopes=SCOPES, state=state, redirect_uri=REDIRECT_URI,
                  code_verifier=code_verifier, autogenerate_code_verifier=autogenerate_code_verifier)
    if GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET:
        config = {"web": {
            "client_id": GOOGLE_CLIENT_ID,
            "client_secret": GOOGLE_CLIENT_SECRET,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [REDIRECT_URI],
        }}
        return Flow.from_client_config(config, **kwargs)
    if CREDENTIALS_FILE.exists():
        return Flow.from_client_secrets_file(str(CREDENTIALS_FILE), **kwargs)
    raise FileNotFoundError("Google sign-in isn't configured: set GOOGLE_CLIENT_ID and "
                            "GOOGLE_CLIENT_SECRET, or add backend/credentials.json.")
