import secrets
from datetime import datetime, timezone
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from app.models import Grievance
from app.repositories.grievance import GrievanceRepository
from app.services.grievance_crypto import GrievanceCipher, GrievanceCryptoError


ALLOWED_TRANSITIONS = {
    "submitted": {"triaged", "rejected"},
    "triaged": {"in_progress", "waiting_on_department", "rejected"},
    "in_progress": {"waiting_on_department", "resolved", "rejected"},
    "waiting_on_department": {"in_progress", "resolved", "rejected"},
    "resolved": {"closed", "in_progress"},
    "closed": {"in_progress"},
    "rejected": {"triaged"},
}


def _cipher() -> GrievanceCipher:
    try:
        return GrievanceCipher.from_settings()
    except GrievanceCryptoError as exc:
        raise HTTPException(
            status_code=503,
            detail="Secure grievance storage is not configured",
        ) from exc


class GrievanceService:
    def __init__(self, repository: GrievanceRepository):
        self.repository = repository

    def list(self, constituency_id=None, status=None, limit=50, offset=0):
        return self.repository.list(constituency_id, status, limit, offset)

    def list_scoped(self, grants, user_id, constituency_id=None, status=None, limit=50, offset=0):
        return self.repository.list_scoped(grants, user_id, constituency_id, status, limit, offset)

    def list_for_super_admin(self, user_id, constituency_id=None, status=None, limit=50, offset=0):
        return self.repository.list_for_super_admin(user_id, constituency_id, status, limit, offset)

    def get(self, grievance_id: UUID) -> Grievance:
        item = self.repository.get(grievance_id)
        if item is None:
            raise HTTPException(status_code=404, detail="Grievance not found")
        return item

    def get_for_update(self, grievance_id: UUID) -> Grievance:
        item = self.repository.get_for_update(grievance_id)
        if item is None:
            raise HTTPException(status_code=404, detail="Grievance not found")
        return item

    def create(self, payload, creator_id) -> Grievance:
        cipher = _cipher()
        constituency = self.repository.get_constituency(payload.constituency_id)
        if constituency is None or not constituency.is_active:
            raise HTTPException(status_code=400, detail="Invalid or inactive constituency")
        if payload.area_id is not None:
            area = self.repository.get_area(payload.area_id)
            if area is None or area.constituency_id != payload.constituency_id or not area.is_active:
                raise HTTPException(status_code=400, detail="Area must be active and belong to the selected constituency")
        if payload.department_id is not None:
            department = self.repository.get_department(payload.department_id)
            if department is None or not department.is_active:
                raise HTTPException(status_code=400, detail="Invalid or inactive department")
        if payload.assigned_to_id is not None:
            assignee = self.repository.get_user(payload.assigned_to_id)
            if assignee is None or not assignee.is_active:
                raise HTTPException(status_code=400, detail="Invalid or inactive assignee")

        try:
            contact = cipher.encrypt_json(
                {
                    "citizen_name": payload.citizen_name,
                    "citizen_mobile": payload.citizen_mobile,
                    "citizen_email": payload.citizen_email,
                },
                "contact",
            )
            content = cipher.encrypt_json(
                {"subject": payload.subject, "description": payload.description},
                "content",
            )
        except GrievanceCryptoError as exc:
            raise HTTPException(status_code=503, detail="Grievance could not be stored securely") from exc

        reference_code = f"GRV-{datetime.now(timezone.utc):%Y%m%d}-{secrets.token_hex(12).upper()}"
        item = Grievance(
            reference_code=reference_code,
            constituency_id=payload.constituency_id,
            area_id=payload.area_id,
            department_id=payload.department_id,
            assigned_to_id=payload.assigned_to_id,
            created_by_id=creator_id,
            category=payload.category,
            priority=payload.priority,
            language=payload.language,
            channel=payload.channel,
            contact_encrypted=contact,
            content_encrypted=content,
            assigned_at=datetime.now(timezone.utc) if payload.assigned_to_id else None,
        )
        try:
            return self.repository.add(item)
        except IntegrityError as exc:
            self.repository.db.rollback()
            raise HTTPException(status_code=409, detail="Grievance could not be saved due to a conflicting record") from exc

    def read_contact(self, item: Grievance) -> dict:
        try:
            contact = _cipher().decrypt_json(item.contact_encrypted, "contact")
            if (
                set(contact) != {"citizen_name", "citizen_mobile", "citizen_email"}
                or not isinstance(contact["citizen_name"], str)
                or not contact["citizen_name"].strip()
                or any(contact[field] is not None and not isinstance(contact[field], str)
                       for field in ("citizen_mobile", "citizen_email"))
            ):
                raise GrievanceCryptoError("Stored grievance contact has an invalid format")
            return contact
        except GrievanceCryptoError as exc:
            raise HTTPException(status_code=503, detail="Grievance contact data is temporarily unavailable") from exc

    def read_content(self, item: Grievance) -> dict:
        try:
            cipher = _cipher()
            result = cipher.decrypt_json(item.content_encrypted, "content")
            if (
                set(result) != {"subject", "description"}
                or not isinstance(result["subject"], str)
                or not result["subject"].strip()
                or not isinstance(result["description"], str)
                or not result["description"].strip()
            ):
                raise GrievanceCryptoError("Stored grievance content has an invalid format")
            resolution = (
                cipher.decrypt_json(item.resolution_encrypted, "resolution").get("summary")
                if item.resolution_encrypted else None
            )
            if resolution is not None and not isinstance(resolution, str):
                raise GrievanceCryptoError("Stored grievance resolution has an invalid format")
            return {**result, "resolution_summary": resolution}
        except GrievanceCryptoError as exc:
            raise HTTPException(status_code=503, detail="Grievance content is temporarily unavailable") from exc

    def update(self, grievance_id: UUID, payload):
        item = self.repository.get_for_update(grievance_id)
        if item is None:
            raise HTTPException(status_code=404, detail="Grievance not found")
        changes = payload.model_dump(exclude_unset=True)
        if "status" in changes and changes["status"] not in ALLOWED_TRANSITIONS[item.status]:
            raise HTTPException(status_code=409, detail=f"Invalid grievance status transition from {item.status}")
        if "department_id" in changes and changes["department_id"] is not None:
            department = self.repository.get_department(changes["department_id"])
            if department is None or not department.is_active:
                raise HTTPException(status_code=400, detail="Invalid or inactive department")
        if "assigned_to_id" in changes and changes["assigned_to_id"] is not None:
            assignee = self.repository.get_user(changes["assigned_to_id"])
            if assignee is None or not assignee.is_active:
                raise HTTPException(status_code=400, detail="Invalid or inactive assignee")
        effective_status = changes.get("status", item.status)
        if effective_status == "resolved" and (
            ("resolution_summary" in changes and not changes["resolution_summary"])
            or ("resolution_summary" not in changes and not item.resolution_encrypted)
        ):
            raise HTTPException(status_code=422, detail="A resolution summary is required to resolve a grievance")
        if "resolution_summary" in changes and effective_status != "resolved":
            raise HTTPException(status_code=422, detail="A resolution summary can only be set when resolving a grievance")

        if "resolution_summary" in changes:
            if changes["resolution_summary"] is None:
                item.resolution_encrypted = None
            else:
                try:
                    item.resolution_encrypted = _cipher().encrypt_json(
                        {"summary": changes["resolution_summary"]}, "resolution"
                    )
                except GrievanceCryptoError as exc:
                    raise HTTPException(status_code=503, detail="Grievance could not be stored securely") from exc
        if "department_id" in changes:
            item.department_id = changes["department_id"]
        if "priority" in changes:
            item.priority = changes["priority"]
        if "assigned_to_id" in changes:
            item.assigned_to_id = changes["assigned_to_id"]
            item.assigned_at = datetime.now(timezone.utc) if item.assigned_to_id else None
        if "status" in changes:
            previous_status = item.status
            item.status = changes["status"]
            if item.status == "resolved":
                item.resolved_at = datetime.now(timezone.utc)
            elif item.status in {"in_progress", "triaged"} and previous_status in {"resolved", "closed", "rejected"}:
                item.resolved_at = None
                item.resolution_encrypted = None
        try:
            self.repository.flush()
            return item
        except IntegrityError as exc:
            self.repository.db.rollback()
            raise HTTPException(status_code=409, detail="Grievance update conflicts with existing records") from exc
