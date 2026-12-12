from urllib.parse import urlsplit, urlunsplit

from fastapi import HTTPException

from app.models.news_monitoring import NewsItem, NewsSource


def canonicalize_url(value: str) -> str:
    try:
        parts = urlsplit(value.strip())
        if parts.scheme.lower() not in {"http", "https"} or not parts.hostname:
            raise ValueError
        if parts.username or parts.password:
            raise ValueError
        host = parts.hostname.encode("idna").decode("ascii").lower()
        port = parts.port
        netloc = host if port is None or (parts.scheme.lower(), port) in {("http", 80), ("https", 443)} else f"{host}:{port}"
        path = parts.path or "/"
        return urlunsplit((parts.scheme.lower(), netloc, path, parts.query, ""))
    except (ValueError, UnicodeError):
        raise HTTPException(status_code=422, detail="A valid public HTTP or HTTPS URL is required")


class NewsMonitoringService:
    def __init__(self, repository):
        self.repository = repository

    def create_source(self, payload, actor_id):
        canonical_url = canonicalize_url(payload.canonical_url)
        existing = [s for s in self.repository.list_sources(include_inactive=True)
                    if s.source_type == payload.source_type and s.canonical_url == canonical_url]
        if existing:
            raise HTTPException(status_code=409, detail="News source already exists")
        source = NewsSource(
            source_type=payload.source_type, name=payload.name,
            canonical_url=canonical_url, language=payload.language,
            created_by_id=actor_id,
        )
        return self.repository.add_source(source)

    def update_source(self, source_id, payload):
        source = self.repository.get_source(source_id)
        if source is None:
            raise HTTPException(status_code=404, detail="News source not found")
        changes = payload.model_dump(exclude_unset=True)
        if not changes:
            raise HTTPException(status_code=422, detail="At least one source field must be supplied")
        for field, value in changes.items():
            setattr(source, field, value)
        return self.repository.update_source(source)

    def capture_item(self, payload, actor_id):
        source = self.repository.get_source(payload.source_id)
        if source is None or not source.is_active:
            raise HTTPException(status_code=404, detail="Active news source not found")
        canonical_url = canonicalize_url(payload.url)
        if self.repository.get_item_by_url(canonical_url) is not None:
            raise HTTPException(status_code=409, detail="This news URL has already been captured")
        if payload.published_at is not None and payload.published_at.tzinfo is None:
            raise HTTPException(status_code=422, detail="Published date must include a timezone")
        if not self.repository.validate_geography(payload.constituency_id, payload.area_id):
            raise HTTPException(status_code=400, detail="Invalid or inactive constituency/area")
        item = NewsItem(
            source_id=source.id, canonical_url=canonical_url,
            headline=payload.headline, summary=payload.summary,
            language=payload.language, published_at=payload.published_at,
            constituency_id=payload.constituency_id, area_id=payload.area_id,
            captured_by_id=actor_id, status="captured",
        )
        return self.repository.add_item(item)
