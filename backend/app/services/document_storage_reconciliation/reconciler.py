"""Read-only comparison of storage inventory and database references."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from .inventory import InventoryFile, InventoryReport


@dataclass(frozen=True, slots=True)
class ReconciliationReport:
    generated_at_utc: datetime
    minimum_age: timedelta
    referenced_files: tuple[InventoryFile, ...]
    unreferenced_candidates: tuple[InventoryFile, ...]
    too_new_to_assess: tuple[InventoryFile, ...]
    missing_referenced_keys: tuple[str, ...]

    @property
    def referenced_count(self) -> int:
        return len(self.referenced_files)

    @property
    def candidate_count(self) -> int:
        return len(self.unreferenced_candidates)

    @property
    def too_new_count(self) -> int:
        return len(self.too_new_to_assess)

    @property
    def missing_reference_count(self) -> int:
        return len(self.missing_referenced_keys)


def reconcile_inventory(
    inventory: InventoryReport,
    referenced_keys: frozenset[str] | set[str],
    *,
    now: datetime | None = None,
    minimum_age: timedelta = timedelta(hours=24),
) -> ReconciliationReport:
    """Compare an inventory with DB references without changing either.

    Files younger than minimum_age are not classified as candidates.
    Missing DB-referenced files are reported separately.
    """
    current_time = now or datetime.now(timezone.utc)

    if current_time.tzinfo is None or current_time.utcoffset() is None:
        raise ValueError("now must be timezone-aware")

    if minimum_age < timedelta(hours=24):
        raise ValueError("minimum_age cannot be less than 24 hours")

    if not isinstance(referenced_keys, (set, frozenset)):
        raise TypeError("referenced_keys must be a set or frozenset")

    current_time = current_time.astimezone(timezone.utc)
    cutoff = current_time - minimum_age

    referenced: list[InventoryFile] = []
    candidates: list[InventoryFile] = []
    too_new: list[InventoryFile] = []
    found_keys: set[str] = set()

    for item in inventory.files:
        found_keys.add(item.storage_key)

        if item.storage_key in referenced_keys:
            referenced.append(item)
        elif item.modified_at_utc > cutoff:
            too_new.append(item)
        else:
            candidates.append(item)

    missing = sorted(set(referenced_keys) - found_keys)

    return ReconciliationReport(
        generated_at_utc=current_time,
        minimum_age=minimum_age,
        referenced_files=tuple(referenced),
        unreferenced_candidates=tuple(candidates),
        too_new_to_assess=tuple(too_new),
        missing_referenced_keys=tuple(missing),
    )
