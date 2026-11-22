
import os
import sys
import io
import json
import hmac
import hashlib
from pathlib import Path
from datetime import datetime, timezone
from uuid import uuid4

from dotenv import load_dotenv
from googleapiclient.http import MediaInMemoryUpload, MediaIoBaseDownload

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR / "backend"))
load_dotenv(ROOT_DIR / ".env")

from app.db.session import SessionLocal
from app.models import AuditLog
from app.services.google_drive import get_google_drive_service


FOLDER_NAME = "SK-GOV360_AUDIT_ANCHORS"
SIGNATURE_ALGORITHM = "HMAC-SHA256"


def canonical_json(data):
    return json.dumps(
        data,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False
    )


def calculate_anchor_hash(payload):
    return hashlib.sha256(
        canonical_json(payload).encode("utf-8")
    ).hexdigest()


def verify_document(document, key):
    document = dict(document)

    signature = document.pop("hmac_signature", None)
    algorithm = document.pop("signature_algorithm", None)
    anchor_hash = document.pop("anchor_hash", None)

    if not signature or not anchor_hash:
        raise RuntimeError("Anchor signature or hash missing.")

    if algorithm != SIGNATURE_ALGORITHM:
        raise RuntimeError("Unsupported signature algorithm.")

    calculated_hash = calculate_anchor_hash(document)

    if not hmac.compare_digest(anchor_hash, calculated_hash):
        raise RuntimeError("Anchor hash verification failed.")

    signed_payload = {
        **document,
        "anchor_hash": anchor_hash
    }

    expected_signature = hmac.new(
        key.encode("utf-8"),
        canonical_json(signed_payload).encode("utf-8"),
        hashlib.sha256
    ).hexdigest()

    if not hmac.compare_digest(signature, expected_signature):
        raise RuntimeError("Anchor HMAC verification failed.")

    return {
        **document,
        "anchor_hash": anchor_hash
    }


def find_anchor_folder(service):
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

    if len(folders) != 1:
        raise RuntimeError(
            f"Expected exactly one anchor folder; found {len(folders)}."
        )

    return folders[0]["id"]


def download_anchor(service, file_id):
    request = service.files().get_media(fileId=file_id)
    buffer = io.BytesIO()
    downloader = MediaIoBaseDownload(buffer, request)

    done = False
    while not done:
        _, done = downloader.next_chunk()

    return json.loads(buffer.getvalue().decode("utf-8"))


def get_all_anchor_files(service, folder_id):
    files = []
    page_token = None

    while True:
        result = service.files().list(
            q=f"'{folder_id}' in parents and trashed = false",
            spaces="drive",
            fields="nextPageToken,files(id,name,mimeType,createdTime)",
            pageSize=1000,
            pageToken=page_token
        ).execute()

        files.extend(
            item for item in result.get("files", [])
            if item.get("name", "").endswith(".json")
        )

        page_token = result.get("nextPageToken")

        if not page_token:
            break

    return files


def verify_existing_chain(service, files, key):
    if not files:
        raise RuntimeError("Genesis anchor not found in Google Drive.")

    verified = []

    for item in files:
        document = download_anchor(service, item["id"])
        payload = verify_document(document, key)

        verified.append({
            "file": item,
            "payload": payload
        })

    verified.sort(
        key=lambda item: item["payload"]["generated_at"]
    )

    previous_hash = None
    seen_ids = set()
    seen_audit_ids = set()

    for item in verified:
        payload = item["payload"]

        anchor_id = payload.get("anchor_id")
        audit_id = payload.get("last_audit_id")

        if not anchor_id or anchor_id in seen_ids:
            raise RuntimeError("Duplicate or missing anchor ID.")

        if audit_id is None or audit_id in seen_audit_ids:
            raise RuntimeError("Duplicate or missing audit ID.")

        if payload.get("previous_anchor_hash") != previous_hash:
            raise RuntimeError("External anchor chain link failed.")

        seen_ids.add(anchor_id)
        seen_audit_ids.add(audit_id)
        previous_hash = payload["anchor_hash"]

    return verified[-1]["payload"], len(verified)


def get_audit_snapshot():
    db = SessionLocal()

    try:
        latest = (
            db.query(AuditLog)
            .order_by(AuditLog.id.desc())
            .first()
        )

        if latest is None or latest.event_hash is None:
            raise RuntimeError(
                "Latest audit record is missing its event hash."
            )

        if latest.hash_version != 1:
            raise RuntimeError("Unsupported audit hash version.")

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

        return {
            "last_audit_id": latest.id,
            "last_event_hash": latest.event_hash,
            "hash_version": latest.hash_version,
            "hashed_record_count": hashed_count,
            "legacy_record_count": legacy_count,
        }

    finally:
        db.close()


def upload_anchor(service, folder_id, document):
    timestamp = datetime.now(timezone.utc).strftime(
        "%Y-%m-%dT%H-%M-%SZ"
    )

    filename = f"audit_anchor_{timestamp}.json"

    content = json.dumps(
        document,
        indent=2,
        ensure_ascii=False
    )

    media = MediaInMemoryUpload(
        content.encode("utf-8"),
        mimetype="application/json",
        resumable=False
    )

    return service.files().create(
        body={
            "name": filename,
            "mimeType": "application/json",
            "parents": [folder_id]
        },
        media_body=media,
        fields="id,name"
    ).execute()

def verify_uploaded_anchor(service, file_id, expected_document, key):
    request = service.files().get_media(fileId=file_id)

    buffer = io.BytesIO()
    downloader = MediaIoBaseDownload(buffer, request)

    done = False
    while not done:
        _, done = downloader.next_chunk()

    downloaded_document = json.loads(
        buffer.getvalue().decode("utf-8")
    )

    # Verify downloaded document's Hash and HMAC
    verified_document = verify_document(
        downloaded_document,
        key
    )

    # Confirm downloaded content matches uploaded content
    if canonical_json(downloaded_document) != canonical_json(expected_document):
        raise RuntimeError(
            "Downloaded anchor does not match uploaded document."
        )

    return verified_document


def main():
    key = os.getenv("AUDIT_ANCHOR_HMAC_KEY")

    if not key or len(key) != 64:
        raise RuntimeError("Valid HMAC key not configured.")

    service = get_google_drive_service()
    folder_id = find_anchor_folder(service)

    files = get_all_anchor_files(service, folder_id)

    previous, chain_count = verify_existing_chain(
        service, files, key
    )

    snapshot = get_audit_snapshot()

    if snapshot["last_audit_id"] <= previous["last_audit_id"]:
        print("\nDAILY AUDIT ANCHOR")
        print("--------------------------------------")
        print("Status: SUCCESS - NO NEW RECORDS")
        print("Previous Audit ID:", previous["last_audit_id"])
        print("Current Audit ID:", snapshot["last_audit_id"])
        print("Duplicate anchor prevented.")
        return

    if (
        snapshot["hashed_record_count"]
        <= previous["hashed_record_count"]
    ):
        print("\nDAILY AUDIT ANCHOR")
        print("--------------------------------------")
        print("Status: SUCCESS - NO NEW HASHED RECORDS")
        print("Anchor creation skipped.")
        return

    payload = {
        "system": "SK-GOV360",
        "anchor_type": "CHAINED_EXTERNAL_AUDIT_ANCHOR",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "anchor_id": str(uuid4()),
        "previous_anchor_hash": previous["anchor_hash"],
        **snapshot,
    }

    anchor_hash = calculate_anchor_hash(payload)

    signed_payload = {
        **payload,
        "anchor_hash": anchor_hash
    }

    signature = hmac.new(
        key.encode("utf-8"),
        canonical_json(signed_payload).encode("utf-8"),
        hashlib.sha256
    ).hexdigest()

    document = {
        **signed_payload,
        "hmac_signature": signature,
        "signature_algorithm": SIGNATURE_ALGORITHM,
    }


    uploaded = upload_anchor(service, folder_id, document)

    verified_document = verify_uploaded_anchor(
        service,
        uploaded["id"],
        document,
        key
    )

    if verified_document["anchor_hash"] != anchor_hash:
        raise RuntimeError("Uploaded anchor hash mismatch.")

    print("\nCHAINED EXTERNAL AUDIT ANCHOR")
    print("--------------------------------------")
    print("Previous Anchors Verified:", chain_count)
    print("Previous Audit ID:", previous["last_audit_id"])
    print("New Audit ID:", snapshot["last_audit_id"])
    print("New Hashed Records:", snapshot["hashed_record_count"])
    print("Drive File:", uploaded["name"])
    print("Drive Upload: SUCCESS")
    print("Drive Download: SUCCESS")
    print("Anchor Hash Verification: PASSED")
    print("HMAC Verification: PASSED")
    print("Overall Verification: PASSED")

    print("--------------------------------------")
    print("Previous Anchors Verified:", chain_count)
    print("Previous Audit ID:", previous["last_audit_id"])
    print("New Audit ID:", snapshot["last_audit_id"])
    print("New Hashed Records:", snapshot["hashed_record_count"])
    print("Anchor Hash:", anchor_hash)
    print("Drive File:", uploaded["name"])
    print("Drive Upload: SUCCESS")


if __name__ == "__main__":
    main()
