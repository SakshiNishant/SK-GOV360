from pathlib import Path

from sqlalchemy import text

from app.services.document_storage_reconciliation import (
    run_document_storage_reconciliation,
)


def test_print_live_document_storage_reconciliation_report(postgres_session):
    database_name = postgres_session.execute(
        text("SELECT current_database()")
    ).scalar_one()

    assert database_name == "sk_gov360_test", (
        f"Refusing to run against unexpected database: {database_name}"
    )

    storage_root = Path(__file__).resolve().parents[2] / "uploads" / "documents"

    import os
    configured_root = os.environ.get("SK_GOV360_DOCUMENT_STORAGE")
    if configured_root:
        storage_root = Path(configured_root)

    assert storage_root.is_dir(), (
        f"Storage root does not exist: {storage_root}"
    )

    report = run_document_storage_reconciliation(
        postgres_session,
        str(storage_root),
    )

    def print_files(title, files):
        print(f"\n========== {title} ({len(files)}) ==========")
        for item in files:
            print(
                f"{item.storage_key} | "
                f"{item.size_bytes} bytes | "
                f"{item.modified_at_utc.isoformat()}"
            )

    print("\n========== DOCUMENT STORAGE RECONCILIATION ==========")
    print(f"Database: {database_name}")
    print(f"Storage root: {storage_root}")
    print(f"Generated at UTC: {report.reconciliation.generated_at_utc.isoformat()}")
    print(f"Minimum age: {report.reconciliation.minimum_age}")

    print("\n========== SUMMARY ==========")
    print(f"Total safe inventory files: {report.total_files}")
    print(f"Total inventory size: {report.total_size_bytes} bytes")
    print(f"DB referenced files present: {report.referenced_count}")
    print(f"Old unreferenced files (>=24h): {report.old_unreferenced_count}")
    print(f"New unreferenced files (<24h): {report.new_unreferenced_count}")
    print(f"DB references missing from storage: {report.missing_storage_count}")
    print(f"Skipped temporary files: {report.inventory.skipped_temp_files}")
    print(f"Skipped unexpected entries: {report.inventory.skipped_unexpected_entries}")
    print(f"Skipped unsafe entries: {report.inventory.skipped_unsafe_entries}")

    print_files("1. ALL SAFE STORAGE INVENTORY", report.inventory.files)
    print_files("2. DB REFERENCED FILES", report.referenced_files)
    print_files("3. OLD UNREFERENCED FILES >= 24 HOURS", report.old_unreferenced_files)
    print_files("4. NEW UNREFERENCED FILES < 24 HOURS", report.new_unreferenced_files)

    print("\n========== 5. DB REFERENCES MISSING FROM STORAGE ==========")
    for storage_key in report.missing_storage_keys:
        print(storage_key)

    print("\n========== END OF REPORT ==========")
