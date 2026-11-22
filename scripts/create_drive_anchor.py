
import os
import sys
import json
import hmac
import hashlib
from pathlib import Path
from datetime import datetime, timezone
from uuid import uuid4

from dotenv import load_dotenv
from googleapiclient.http import MediaInMemoryUpload

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR / "backend"))

load_dotenv(ROOT_DIR / ".env")

from app.db.session import SessionLocal
from app.models import AuditLog
from app.services.google_drive import get_google_drive_service


FOLDER_NAME = "SK-GOV360_AUDIT_ANCHORS"


def canonical_json(data):
    return json.dumps(
        data,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False
    )


def get_audit_snapshot():
    db = SessionLocal()

    try:
        hashed_count = (
            db.query(AuditLog)
            .filter(AuditLog.event_hash.isnot(None))
            .count()
        )

        legacy_count = (
            db.query(AuditLog)
            .filter(AuditLog.event_hash.is_(None))
            .count()
        )

        latest = (
            db.query(AuditLog)
            .filter(AuditLog.event_hash.isnot(None))
            .order_by(AuditLog.id.desc())
            .first()
        )

        if latest is None:
            raise RuntimeError("No hashed audit records found.")

        if latest.hash_version != 1:
            raise RuntimeError("Unsupported audit hash version.")

        return {
            "last_audit_id": latest.id,
            "last_event_hash": latest.event_hash,
            "hash_version": latest.hash_version,
            "hashed_record_count": hashed_count,
            "legacy_record_count": legacy_count,
        }

    finally:
        db.close()


def find_or_create_folder(service):
    result = service.files().list(
        q=(
            "name = 'SK-GOV360_AUDIT_ANCHORS' "
            "and mimeType = 'application/vnd.google-apps.folder' "
            "and trashed = false"
        ),
        spaces="drive",
        fields="files(id,name)",
        pageSize=100
    ).execute()

    folders = result.get("files", [])

    if folders:
        return folders[0]["id"]

    folder = service.files().create(
        body={
            "name": FOLDER_NAME,
            "mimeType": "application/vnd.google-apps.folder"
        },
        fields="id,name"
    ).execute()

    return folder["id"]


def main():
    key = os.getenv("AUDIT_ANCHOR_HMAC_KEY")

    if not key or len(key) != 64:
        raise RuntimeError("Valid HMAC key not configured.")

    snapshot = get_audit_snapshot()

    payload = {
        "system": "SK-GOV360",
        "anchor_type": "INITIAL_EXTERNAL_AUDIT_ANCHOR",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "anchor_id": str(uuid4()),
        "previous_anchor_hash": None,
        **snapshot,
    }

    anchor_hash = hashlib.sha256(
        canonical_json(payload).encode("utf-8")
    ).hexdigest()

    signed_payload = {
        **payload,
        "anchor_hash": anchor_hash,
    }

    signature = hmac.new(
        key.encode("utf-8"),
        canonical_json(signed_payload).encode("utf-8"),
        hashlib.sha256
    ).hexdigest()

    anchor_document = {
        **signed_payload,
        "hmac_signature": signature,
        "signature_algorithm": "HMAC-SHA256",
    }

    content = json.dumps(
        anchor_document,
        indent=2,
        ensure_ascii=False
    )

    service = get_google_drive_service()
    folder_id = find_or_create_folder(service)

    timestamp = datetime.now(timezone.utc).strftime(
        "%Y-%m-%dT%H-%M-%SZ"
    )

    filename = f"audit_anchor_initial_{timestamp}.json"

    media = MediaInMemoryUpload(
        content.encode("utf-8"),
        mimetype="application/json",
        resumable=False
    )

    uploaded = service.files().create(
        body={
            "name": filename,
            "mimeType": "application/json",
            "parents": [folder_id]
        },
        media_body=media,
        fields="id,name,webViewLink"
    ).execute()

    print("\nEXTERNAL AUDIT ANCHOR UPLOADED")
    print("--------------------------------")
    print("File:", uploaded.get("name"))
    print("Audit Record ID:", snapshot["last_audit_id"])
    print("Hashed Records:", snapshot["hashed_record_count"])
    print("Legacy Records:", snapshot["legacy_record_count"])
    print("Anchor Hash:", anchor_hash)
    print("Drive File ID:", uploaded.get("id"))
    print("HMAC Signature: Generated")


if __name__ == "__main__":
    main()
