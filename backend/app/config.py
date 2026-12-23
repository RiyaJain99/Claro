import os
from os import environ
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
# override=True: the .env file wins over an old key exported in the shell (a common cause of
# "Invalid API Key" after the key in .env was replaced). Hosted servers have no .env file.
if not os.environ.get("CLARO_SKIP_DOTENV"):      # tests use their own settings
    load_dotenv(BASE_DIR / "app" / ".env", override=True)

# Google OAuth client: GOOGLE_CLIENT_ID + GOOGLE_CLIENT_SECRET (used in
# production, e.g. Hugging Face secrets), or a credentials.json file locally.
CREDENTIALS_FILE = BASE_DIR / "credentials.json"
GOOGLE_CLIENT_ID = environ.get("GOOGLE_CLIENT_ID", "").strip()
GOOGLE_CLIENT_SECRET = environ.get("GOOGLE_CLIENT_SECRET", "").strip()

REDIRECT_URI = environ.get("REDIRECT_URI", "http://localhost:8001/auth/callback")
FRONTEND_URL = environ.get("FRONTEND_URL", "http://localhost:5173")

# Gmail access Claro asks for: read mail, and modify (create drafts, send replies).
SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.modify",
]
