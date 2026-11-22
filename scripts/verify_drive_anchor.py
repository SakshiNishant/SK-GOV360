
import os
import sys
import json
import hmac
import hashlib
from pathlib import Path

from dotenv import load_dotenv
from googleapiclient.http import MediaIoBaseDownload
import io

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR / "backend"))

load_dotenv(ROOT_DIR / ".env")

from app.services.google_drive import get_google_drive_service


def canonical_json(data):
    return json.dumps(
        data,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False
    )


def main():
    if len(sys.argv) != 2:
        print("Usage: python scripts/verify_drive_anchor.py DRIVE_FILE_ID")
        return

    key = os.getenv("AUDIT_ANCHOR_HMAC_KEY")

    if not key or len(key) != 64:
        raise RuntimeError("Invalid HMAC key configuration.")

    file_id = sys.argv[1]
    service = get_google_drive_service()

    request = service.files().get_media(fileId=file_id)
    buffer = io.BytesIO()
    downloader = MediaIoBaseDownload(buffer, request)

    done = False
    while not done:
        _, done = downloader.next_chunk()

    document = json.loads(buffer.getvalue().decode("utf-8"))

    signature = document.pop("hmac_signature")
    algorithm = document.pop("signature_algorithm")

    if algorithm != "HMAC-SHA256":
        raise RuntimeError("Unexpected signature algorithm.")

    anchor_hash = document.pop("anchor_hash")

    calculated_anchor_hash = hashlib.sha256(
        canonical_json({
            k: v for k, v in document.items()
        }).encode("utf-8")
    ).hexdigest()

    signed_payload = {
        **document,
        "anchor_hash": anchor_hash
    }

    expected_signature = hmac.new(
        key.encode("utf-8"),
        canonical_json(signed_payload).encode("utf-8"),
        hashlib.sha256
    ).hexdigest()

    print("\nGOOGLE DRIVE ANCHOR VERIFICATION")
    print("--------------------------------")

    hash_valid = hmac.compare_digest(
        anchor_hash,
        calculated_anchor_hash
    )

    signature_valid = hmac.compare_digest(
        signature,
        expected_signature
    )

    print("Anchor Hash:", "PASSED" if hash_valid else "FAILED")
    print("HMAC Signature:", "PASSED" if signature_valid else "FAILED")

    if hash_valid and signature_valid:
        print("OVERALL VERIFICATION: PASSED")
    else:
        print("OVERALL VERIFICATION: FAILED")


if __name__ == "__main__":
    main()
