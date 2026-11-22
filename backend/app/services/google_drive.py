
import os
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build


ROOT_DIR = Path(__file__).resolve().parents[3]

CLIENT_SECRET_FILE = (
    ROOT_DIR / "config" / "google" / "client_secret.json"
)

TOKEN_FILE = (
    ROOT_DIR / "config" / "google" / "token.json"
)

SCOPES = [
    "https://www.googleapis.com/auth/drive.file"
]


def get_google_drive_service():
    """Authenticate and return Google Drive API service."""

    credentials = None

    if TOKEN_FILE.exists():
        credentials = Credentials.from_authorized_user_file(
            str(TOKEN_FILE),
            SCOPES
        )

    if credentials and credentials.expired and credentials.refresh_token:
        credentials.refresh(Request())

    if not credentials or not credentials.valid:
        if not CLIENT_SECRET_FILE.exists():
            raise FileNotFoundError(
                "Google OAuth client_secret.json not found."
            )

        flow = InstalledAppFlow.from_client_secrets_file(
            str(CLIENT_SECRET_FILE),
            SCOPES
        )

        credentials = flow.run_local_server(
            port=0,
            access_type="offline",
            prompt="consent"
        )

    TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)

    TOKEN_FILE.write_text(
        credentials.to_json(),
        encoding="utf-8"
    )

    return build(
        "drive",
        "v3",
        credentials=credentials
    )


def test_google_drive_connection():
    service = get_google_drive_service()

    result = service.about().get(
        fields="user(displayName,emailAddress)"
    ).execute()

    return result.get("user", {})
