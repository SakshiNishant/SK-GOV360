
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR / "backend"))

from app.services.google_drive import get_google_drive_service

FOLDER_ID = "1FWTyzi7fdTkKif70U0TsnjBW4EHGQwLF"

service = get_google_drive_service()

result = service.files().list(
    q=f"'{FOLDER_ID}' in parents and trashed=false",
    fields="files(id,name,mimeType)",
    pageSize=100
).execute()

print("\nGOOGLE DRIVE ANCHOR FILES")
print("-" * 40)

for file in result.get("files", []):
    print("Name:", file["name"])
    print("ID:", file["id"])
    print("Type:", file["mimeType"])
    print("-" * 40)
