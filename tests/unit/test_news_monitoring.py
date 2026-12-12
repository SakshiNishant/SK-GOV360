from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.services.news_monitoring import NewsMonitoringService, canonicalize_url


def test_canonicalize_url_normalizes_host_port_and_fragment():
    assert canonicalize_url("HTTPS://Example.COM:443/news?id=1#section") == "https://example.com/news?id=1"


@pytest.mark.parametrize("url", ["javascript:alert(1)", "file:///etc/passwd", "https://user:pass@example.com/a", "not-a-url"])
def test_canonicalize_url_rejects_unsafe_or_invalid_urls(url):
    with pytest.raises(HTTPException) as exc:
        canonicalize_url(url)
    assert exc.value.status_code == 422


class FakeRepository:
    def __init__(self):
        self.sources = []
        self.items = []
        self.valid_geo = True

    def list_sources(self, include_inactive=False):
        return self.sources

    def get_source(self, source_id):
        return next((s for s in self.sources if s.id == source_id), None)

    def add_source(self, source):
        saved = SimpleNamespace(id=uuid4(), source_type=source.source_type, name=source.name, canonical_url=source.canonical_url, language=source.language, is_active=True)
        self.sources.append(saved)
        return saved

    def update_source(self, source):
        return source

    def get_item_by_url(self, url):
        return next((i for i in self.items if i.canonical_url == url), None)

    def validate_geography(self, constituency_id, area_id):
        return self.valid_geo

    def add_item(self, item):
        saved = SimpleNamespace(id=uuid4(), source_id=item.source_id, canonical_url=item.canonical_url, headline=item.headline, summary=item.summary, language=item.language, published_at=item.published_at, constituency_id=item.constituency_id, area_id=item.area_id, captured_by_id=item.captured_by_id, status=item.status)
        self.items.append(saved)
        return saved


def test_create_source_and_capture_news_item():
    repo = FakeRepository()
    service = NewsMonitoringService(repo)
    actor_id = uuid4()
    source = service.create_source(SimpleNamespace(
        source_type="digital_news", name="Local News",
        canonical_url="HTTPS://Example.COM/", language="mr",
    ), actor_id)
    item = service.capture_item(SimpleNamespace(
        source_id=source.id, url="https://example.com/story#top",
        headline="स्थानिक बातमी", summary=None, language="mr",
        published_at=None, constituency_id=uuid4(), area_id=None,
    ), actor_id)
    assert item.canonical_url == "https://example.com/story"
    assert item.status == "captured"
    assert item.captured_by_id == actor_id


def test_duplicate_source_is_rejected():
    repo = FakeRepository()
    service = NewsMonitoringService(repo)
    payload = SimpleNamespace(source_type="newspaper", name="Paper", canonical_url="https://paper.example/", language="mr")
    service.create_source(payload, uuid4())
    with pytest.raises(HTTPException) as exc:
        service.create_source(payload, uuid4())
    assert exc.value.status_code == 409


def test_duplicate_news_url_is_rejected():
    repo = FakeRepository()
    service = NewsMonitoringService(repo)
    actor_id = uuid4()
    source = service.create_source(SimpleNamespace(
        source_type="newspaper", name="Paper", canonical_url="https://paper.example/", language="mr",
    ), actor_id)
    payload = SimpleNamespace(
        source_id=source.id, url="https://paper.example/story",
        headline="Headline", summary=None, language="en",
        published_at=None, constituency_id=uuid4(), area_id=None,
    )
    service.capture_item(payload, actor_id)
    with pytest.raises(HTTPException) as exc:
        service.capture_item(payload, actor_id)
    assert exc.value.status_code == 409


def test_capture_rejects_inactive_source_and_invalid_geography():
    repo = FakeRepository()
    service = NewsMonitoringService(repo)
    actor_id = uuid4()
    source = service.create_source(SimpleNamespace(
        source_type="youtube", name="Channel", canonical_url="https://youtube.com/@channel", language="mr",
    ), actor_id)
    source.is_active = False
    with pytest.raises(HTTPException) as exc:
        service.capture_item(SimpleNamespace(source_id=source.id), actor_id)
    assert exc.value.status_code == 404
    source.is_active = True
    repo.valid_geo = False
    with pytest.raises(HTTPException) as exc:
        service.capture_item(SimpleNamespace(
            source_id=source.id, url="https://youtube.com/watch?v=1",
            headline="Headline", summary=None, language="mr", published_at=None,
            constituency_id=uuid4(), area_id=None,
        ), actor_id)
    assert exc.value.status_code == 400


def test_news_item_list_query_applies_scope_before_pagination():
    from sqlalchemy.dialects import postgresql
    from app.core.access_scope import GeographyLevel, GeographyScope, ScopeGrant
    from app.repositories.news_monitoring import NewsMonitoringRepository

    constituency_id = uuid4()
    record_id = uuid4()

    class FakeScalars:
        def all(self):
            return []

    class FakeDb:
        statement = None
        def scalars(self, statement):
            self.statement = statement
            return FakeScalars()

    db = FakeDb()
    repository = NewsMonitoringRepository(db)
    repository.list_items(
        grants=(ScopeGrant(
            geography=GeographyScope(GeographyLevel.CONSTITUENCY, str(constituency_id)),
            record_ids=frozenset({str(record_id)}),
        ),),
        limit=10,
        offset=20,
    )
    sql = str(db.statement.compile(dialect=postgresql.dialect()))
    assert "news_items.constituency_id" in sql
    assert "news_items.id IN" in sql
    assert "LIMIT" in sql and "OFFSET" in sql


def test_news_item_list_query_fails_closed_without_scope_grants():
    from app.repositories.news_monitoring import NewsMonitoringRepository

    class FakeDb:
        def scalars(self, statement):
            raise AssertionError("A query must not run without authorized grants")

    assert NewsMonitoringRepository(FakeDb()).list_items(grants=()) == []


def test_news_item_list_query_super_admin_bypass_is_explicit():
    from app.repositories.news_monitoring import NewsMonitoringRepository

    class FakeScalars:
        def all(self):
            return []

    class FakeDb:
        statement = None
        def scalars(self, statement):
            self.statement = statement
            return FakeScalars()

    db = FakeDb()
    NewsMonitoringRepository(db).list_items(super_admin=True)
    sql = str(db.statement)
    assert "WHERE" not in sql


def test_update_source_can_deactivate_and_reactivate():
    from app.schemas.news_monitoring import NewsSourceUpdate

    repo = FakeRepository()
    service = NewsMonitoringService(repo)
    source = service.create_source(SimpleNamespace(
        source_type="newspaper", name="Paper",
        canonical_url="https://paper.example/", language="mr",
    ), uuid4())

    inactive = service.update_source(source.id, NewsSourceUpdate(is_active=False))
    assert inactive.is_active is False

    active = service.update_source(source.id, NewsSourceUpdate(is_active=True))
    assert active.is_active is True


def test_update_source_rejects_missing_source():
    from app.schemas.news_monitoring import NewsSourceUpdate

    service = NewsMonitoringService(FakeRepository())
    with pytest.raises(HTTPException) as exc:
        service.update_source(uuid4(), NewsSourceUpdate(is_active=False))
    assert exc.value.status_code == 404


def test_source_update_rejects_explicit_null_fields():
    from pydantic import ValidationError
    from app.schemas.news_monitoring import NewsSourceUpdate

    with pytest.raises(ValidationError):
        NewsSourceUpdate(is_active=None)
    with pytest.raises(ValidationError):
        NewsSourceUpdate(name=None)
from types import SimpleNamespace
from uuid import uuid4

import pytest


@pytest.mark.anyio
async def test_enqueue_rss_ingestion_checks_constituency_scope_and_uses_authenticated_actor(monkeypatch):
    from app.api.routes import news_monitoring as routes

    source_id, constituency_id, actor_id, job_id = (uuid4() for _ in range(4))
    captured = {}

    def scope_check(**kwargs):
        captured["scope_requirement"] = kwargs["requirement"]

    class FakeStore:
        async def enqueue(self, **kwargs):
            captured["enqueue"] = kwargs
            return job_id

    monkeypatch.setattr(routes, "require_scoped_access", scope_check)
    monkeypatch.setattr(routes, "PostgresNewsIngestionStore", FakeStore)

    response = await routes.enqueue_rss_ingestion(
        source_id=source_id,
        payload=SimpleNamespace(constituency_id=constituency_id, area_id=None, max_attempts=2),
        current_user=SimpleNamespace(id=actor_id),
        scope_resolver=object(),
    )

    requirement = captured["scope_requirement"]
    assert requirement.geography.level.value == "constituency"
    assert requirement.geography.identifier == str(constituency_id)
    assert response.job_id == job_id
    assert captured["enqueue"] == {
        "source_id": source_id,
        "requested_by_id": actor_id,
        "captured_by_id": actor_id,
        "constituency_id": constituency_id,
        "area_id": None,
        "max_attempts": 2,
    }


@pytest.mark.anyio
async def test_cancel_rss_ingestion_checks_job_constituency_scope_and_audits_actor(monkeypatch):
    from app.api.routes import news_monitoring as routes

    job_id, constituency_id, actor_id = uuid4(), uuid4(), uuid4()
    captured = {}

    class FakeDB:
        def get(self, model, identifier):
            assert identifier == job_id
            return SimpleNamespace(constituency_id=constituency_id)

    def scope_check(**kwargs):
        captured["scope_requirement"] = kwargs["requirement"]

    class FakeStore:
        async def cancel(self, requested_job_id, *, actor_id):
            captured["cancel"] = (requested_job_id, actor_id)
            return True

    monkeypatch.setattr(routes, "require_scoped_access", scope_check)
    monkeypatch.setattr(routes, "PostgresNewsIngestionStore", FakeStore)

    response = await routes.cancel_rss_ingestion(
        job_id=job_id,
        db=FakeDB(),
        current_user=SimpleNamespace(id=actor_id),
        scope_resolver=object(),
    )

    requirement = captured["scope_requirement"]
    assert requirement.geography.level.value == "constituency"
    assert requirement.geography.identifier == str(constituency_id)
    assert response.job_id == job_id
    assert captured["cancel"] == (job_id, actor_id)
