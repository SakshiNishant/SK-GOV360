"""Read-only orchestration for document storage reconciliation."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from .inventory import InventoryReport, build_inventory
from .reconciler import ReconciliationReport, reconcile_inventory
from .references import load_storage_references


@dataclass(frozen=True, slots=True)
class DocumentStorageReconciliationReport:
    inventory: InventoryReport
    reconciliation: ReconciliationReport

    @property
    def total_files(self) -> int:
        return self.inventory.file_count

    @property
    def total_size_bytes(self) -> int:
        return self.inventory.total_size_bytes

    @property
    def referenced_files(self):
        return self.reconciliation.referenced_files

    @property
    def old_unreferenced_files(self):
        return self.reconciliation.unreferenced_candidates

    @property
    def new_unreferenced_files(self):
        return self.reconciliation.too_new_to_assess

    @property
    def missing_storage_keys(self) -> tuple[str, ...]:
        return self.reconciliation.missing_referenced_keys

    @property
    def referenced_count(self) -> int:
        return self.reconciliation.referenced_count

    @property
    def old_unreferenced_count(self) -> int:
        return self.reconciliation.candidate_count

    @property
    def new_unreferenced_count(self) -> int:
        return self.reconciliation.too_new_count

    @property
    def missing_storage_count(self) -> int:
        return self.reconciliation.missing_reference_count


def run_document_storage_reconciliation(
    db: Session,
    storage_root: str,
    *,
    now: datetime | None = None,
    minimum_age: timedelta = timedelta(hours=24),
) -> DocumentStorageReconciliationReport:
    """Build a complete read-only inventory/reference reconciliation.

    Filesystem or database errors propagate. No partial report is returned.
    No files or database records are modified.
    """
    inventory = build_inventory(storage_root)

    # Never continue with an incomplete or failed DB reference query.
    referenced_keys = load_storage_references(db)

    reconciliation = reconcile_inventory(
        inventory,
        referenced_keys,
        now=now,
        minimum_age=minimum_age,
    )

    return DocumentStorageReconciliationReport(
        inventory=inventory,
        reconciliation=reconciliation,
    )
