import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR / "backend"))

from app.services.google_drive import (
    test_google_drive_connection as _test_google_drive_connection,
)


if __name__ == "__main__":
    print("Connecting to Google Drive...")

    user = _test_google_drive_connection()

    print("\nGOOGLE DRIVE CONNECTION SUCCESSFUL")
    print("----------------------------------")
    print("Display Name:", user.get("displayName"))
    print("Email:", user.get("emailAddress"))
