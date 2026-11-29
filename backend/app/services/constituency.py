from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from app.models.constituency import Constituency, ConstituencyArea
from app.repositories.constituency import ConstituencyRepository


def _constraint_name(error: IntegrityError) -> str | None:
    original = getattr(error, "orig", None)
    diagnostic = getattr(original, "diag", None)
    return getattr(diagnostic, "constraint_name", None)


class ConstituencyService:
    def __init__(self, repository: ConstituencyRepository):
        self.repository = repository

    def list(self):
        return self.repository.list_constituencies()

    def get(self, constituency_id):
        item = self.repository.get_constituency(constituency_id)
        if item is None:
            raise HTTPException(status_code=404, detail="Constituency not found")
        return item

    def create(self, data, user_id):
        code = data.code.strip().upper()
        if self.repository.get_by_code(code):
            raise HTTPException(
                status_code=409,
                detail="Constituency code already exists",
            )

        item = Constituency(
            name=data.name.strip(),
            code=code,
            district=data.district.strip(),
            state=data.state.strip(),
            description=data.description,
            created_by=user_id,
        )

        try:
            return self.repository.create_constituency(item)
        except IntegrityError as exc:
            self.repository.db.rollback()
            if _constraint_name(exc) in {"uq_constituency_code", "uq_constituency_code_ci"}:
                raise HTTPException(
                    status_code=409,
                    detail="Constituency code already exists",
                ) from exc
            raise

    def update(self, constituency_id, data, user_id):
        item = self.get(constituency_id)
        changes = data.model_dump(exclude_unset=True)

        if not changes:
            raise HTTPException(
                status_code=422,
                detail="At least one field must be provided",
            )

        for key, value in changes.items():
            if isinstance(value, str) and key in {"name", "district", "state"}:
                value = value.strip()
            setattr(item, key, value)

        item.updated_by = user_id

        try:
            self.repository.db.flush()
            return item
        except IntegrityError as exc:
            self.repository.db.rollback()
            if _constraint_name(exc) in {"uq_constituency_code", "uq_constituency_code_ci"}:
                raise HTTPException(
                    status_code=409,
                    detail="Constituency code already exists",
                ) from exc
            raise

    def create_area(self, data, user_id):
        self.get(data.constituency_id)

        if data.parent_id:
            parent = self.repository.db.get(ConstituencyArea, data.parent_id)
            if parent is None or parent.constituency_id != data.constituency_id:
                raise HTTPException(
                    status_code=400,
                    detail="Invalid parent area",
                )

        item = ConstituencyArea(
            constituency_id=data.constituency_id,
            name=data.name.strip(),
            code=data.code.strip().upper(),
            area_type=data.area_type,
            parent_id=data.parent_id,
            created_by=user_id,
        )

        try:
            return self.repository.create_area(item)
        except IntegrityError as exc:
            self.repository.db.rollback()
            if _constraint_name(exc) in {"uq_constituency_area_code", "uq_constituency_area_code_ci"}:
                raise HTTPException(
                    status_code=409,
                    detail="Area code already exists",
                ) from exc
            raise

    def list_areas(self, constituency_id):
        self.get(constituency_id)
        return self.repository.list_areas(constituency_id)
