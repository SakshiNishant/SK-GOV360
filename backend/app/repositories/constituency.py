from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.models.constituency import Constituency, ConstituencyArea


class ConstituencyRepository:
    def __init__(self, db: Session):
        self.db = db

    def list_constituencies(self):
        return list(self.db.scalars(
            select(Constituency).order_by(Constituency.name)
        ).all())

    def get_constituency(self, constituency_id):
        return self.db.get(Constituency, constituency_id)

    def get_by_code(self, code: str):
        return self.db.scalar(
            select(Constituency).where(func.upper(Constituency.code) == code.strip().upper())
        )

    def create_constituency(self, item: Constituency):
        self.db.add(item)
        self.db.flush()
        return item

    def list_areas(self, constituency_id):
        return list(self.db.scalars(
            select(ConstituencyArea)
            .where(ConstituencyArea.constituency_id == constituency_id)
            .order_by(ConstituencyArea.name)
        ).all())

    def create_area(self, item: ConstituencyArea):
        self.db.add(item)
        self.db.flush()
        return item
