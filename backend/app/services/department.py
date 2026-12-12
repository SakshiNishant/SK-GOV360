from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from app.models import Department, DepartmentOffice
from app.repositories.department import DepartmentRepository


def _constraint_name(error: IntegrityError) -> str | None:
    original = getattr(error, "orig", None)
    diagnostic = getattr(original, "diag", None)
    return getattr(diagnostic, "constraint_name", None)


class DepartmentService:
    def __init__(self, repository: DepartmentRepository):
        self.repository = repository

    def list(self, include_inactive: bool = False):
        return self.repository.list(include_inactive)

    def create(self, payload):
        code = payload.code.strip().upper()
        if self.repository.get_by_code(code):
            raise HTTPException(status_code=409, detail="Department code already exists")
        if payload.parent_id and self.repository.get(payload.parent_id) is None:
            raise HTTPException(status_code=400, detail="Invalid parent department")

        department = Department(
            code=code,
            name_en=payload.name_en.strip(),
            name_mr=payload.name_mr,
            name_hi=payload.name_hi,
            department_type=payload.department_type,
            parent_id=payload.parent_id,
            description=payload.description,
        )
        try:
            return self.repository.add(department)
        except IntegrityError as exc:
            self.repository.db.rollback()
            if _constraint_name(exc) in {"uq_departments_code", "uq_departments_code_ci"}:
                raise HTTPException(status_code=409, detail="Department code already exists") from exc
            raise

    def get(self, department_id):
        department = self.repository.get(department_id)
        if department is None:
            raise HTTPException(status_code=404, detail="Department not found")
        return department

    def update(self, department_id, payload):
        if "parent_id" in payload.model_fields_set:
            self.repository.lock_hierarchy()
        department = self.get(department_id)
        changes = payload.model_dump(exclude_unset=True)
        if "parent_id" in changes:
            parent_id = changes["parent_id"]
            if parent_id is not None:
                if parent_id == department.id:
                    raise HTTPException(status_code=400, detail="A department cannot be its own parent")
                parent = self.repository.get(parent_id)
                if parent is None:
                    raise HTTPException(status_code=400, detail="Invalid parent department")
                # Walk the proposed parent's ancestors; reject any move below a descendant.
                visited = set()
                cursor = parent
                while cursor is not None:
                    if cursor.id == department.id:
                        raise HTTPException(status_code=400, detail="Department hierarchy cannot contain a cycle")
                    if cursor.id in visited:
                        raise HTTPException(status_code=409, detail="Existing department hierarchy contains a cycle")
                    visited.add(cursor.id)
                    cursor = self.repository.get(cursor.parent_id) if cursor.parent_id else None

        for key, value in changes.items():
            setattr(department, key, value)
        try:
            self.repository.flush()
            return department
        except IntegrityError as exc:
            self.repository.db.rollback()
            if _constraint_name(exc) in {"uq_departments_code", "uq_departments_code_ci"}:
                raise HTTPException(status_code=409, detail="Department code already exists") from exc
            raise

    def list_offices(self, constituency_id, include_inactive: bool = False):
        return self.repository.list_offices(constituency_id, include_inactive)

    def get_office(self, office_id):
        office = self.repository.get_office(office_id)
        if office is None:
            raise HTTPException(status_code=404, detail="Department office not found")
        return office

    def update_office(self, office_id, payload):
        office = self.get_office(office_id)
        changes = payload.model_dump(exclude_unset=True)
        if not changes:
            raise HTTPException(status_code=422, detail="At least one office field must be supplied")
        for field, value in changes.items():
            setattr(office, field, value)
        self.repository.flush()
        return office

    def create_office(self, payload):
        if self.get(payload.department_id).is_active is False:
            raise HTTPException(status_code=409, detail="Cannot add an office to an inactive department")
        if self.repository.get_constituency(payload.constituency_id) is None:
            raise HTTPException(status_code=400, detail="Invalid constituency")
        if payload.area_id is not None:
            area = self.repository.get_area(payload.area_id)
            if area is None or area.constituency_id != payload.constituency_id:
                raise HTTPException(status_code=400, detail="Area must belong to the selected constituency")
        return self.repository.add_office(
            DepartmentOffice(
                department_id=payload.department_id,
                constituency_id=payload.constituency_id,
                area_id=payload.area_id,
                name_en=payload.name_en,
                name_mr=payload.name_mr,
                name_hi=payload.name_hi,
                address=payload.address,
                public_phone=payload.public_phone,
                public_email=payload.public_email,
            )
        )
