from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Department, DepartmentOffice, Constituency, ConstituencyArea


class DepartmentRepository:
    def __init__(self, db: Session):
        self.db = db

    def list(self, include_inactive: bool = False):
        statement = select(Department)
        if not include_inactive:
            statement = statement.where(Department.is_active.is_(True))
        return list(self.db.scalars(statement.order_by(Department.name_en)).all())

    def get(self, department_id):
        return self.db.get(Department, department_id)

    def get_by_code(self, code: str):
        return self.db.scalar(
            select(Department).where(func.upper(Department.code) == code.upper())
        )

    def add(self, department: Department):
        self.db.add(department)
        self.db.flush()
        return department

    def flush(self):
        self.db.flush()

    def lock_hierarchy(self):
        self.db.execute(select(func.pg_advisory_xact_lock(720360, 2)))

    def list_offices(self, constituency_id, include_inactive: bool = False):
        statement = select(DepartmentOffice).where(
            DepartmentOffice.constituency_id == constituency_id,
        )
        if not include_inactive:
            statement = statement.where(DepartmentOffice.is_active.is_(True))
        statement = statement.order_by(DepartmentOffice.name_en)
        return list(self.db.scalars(statement).all())

    def get_office(self, office_id):
        return self.db.get(DepartmentOffice, office_id)

    def add_office(self, office: DepartmentOffice):
        self.db.add(office)
        self.db.flush()
        return office

    def get_constituency(self, constituency_id):
        return self.db.get(Constituency, constituency_id)

    def get_area(self, area_id):
        return self.db.get(ConstituencyArea, area_id)
