from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.models import Constituency, ConstituencyArea
from app.core.access_scope import GeographyLevel, ScopeGrant
from app.models.news_monitoring import NewsItem, NewsSource


class NewsMonitoringRepository:
    def __init__(self, db: Session):
        self.db = db

    def list_sources(self, include_inactive: bool = False):
        statement = select(NewsSource)
        if not include_inactive:
            statement = statement.where(NewsSource.is_active.is_(True))
        return list(self.db.scalars(statement.order_by(NewsSource.name, NewsSource.id)).all())

    def get_source(self, source_id):
        return self.db.get(NewsSource, source_id)

    def add_source(self, source):
        self.db.add(source)
        self.db.flush()
        return source

    def update_source(self, source):
        self.db.flush()
        return source

    def list_items(
        self, *, constituency_id=None, language=None, limit=50, offset=0,
        grants: tuple[ScopeGrant, ...] = (), super_admin: bool = False,
    ):
        statement = select(NewsItem)
        if not super_admin:
            predicates = []
            for grant in grants:
                if (
                    grant.geography is None
                    or grant.geography.level is not GeographyLevel.CONSTITUENCY
                    or grant.organization is not None
                ):
                    continue
                try:
                    granted_constituency_id = UUID(grant.geography.identifier)
                except (TypeError, ValueError):
                    continue
                predicate = NewsItem.constituency_id == granted_constituency_id
                if grant.record_ids:
                    try:
                        record_ids = [UUID(value) for value in grant.record_ids]
                    except (TypeError, ValueError):
                        continue
                    predicate = and_(predicate, NewsItem.id.in_(record_ids))
                predicates.append(predicate)
            if not predicates:
                return []
            statement = statement.where(or_(*predicates))
        if constituency_id is not None:
            statement = statement.where(NewsItem.constituency_id == constituency_id)
        if language:
            statement = statement.where(NewsItem.language == language)
        statement = statement.order_by(
            NewsItem.published_at.desc().nulls_last(),
            NewsItem.created_at.desc(),
            NewsItem.id,
        ).limit(limit).offset(offset)
        return list(self.db.scalars(statement).all())

    def get_item_by_url(self, canonical_url):
        return self.db.scalar(select(NewsItem).where(NewsItem.canonical_url == canonical_url))

    def validate_geography(self, constituency_id, area_id):
        constituency = self.db.get(Constituency, constituency_id)
        if constituency is None or not constituency.is_active:
            return False
        if area_id is not None:
            area = self.db.get(ConstituencyArea, area_id)
            if area is None or area.constituency_id != constituency_id or not area.is_active:
                return False
        return True

    def add_item(self, item):
        self.db.add(item)
        self.db.flush()
        return item
