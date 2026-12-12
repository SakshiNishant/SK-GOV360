from datetime import datetime,timezone
from app.repositories.analytics import AnalyticsRepository
from app.models.office_task import OfficeTask

class FakeResult:
    def __init__(self,rows): self.rows=rows
    def all(self): return self.rows
class FakeDB:
    def __init__(self,rows): self.rows=rows; self.calls=0
    def execute(self,statement): self.calls+=1; return FakeResult(self.rows)

def test_analytics_aggregates_only_status_counts_and_latest_record_time():
    latest=datetime(2026,12,11,tzinfo=timezone.utc); db=FakeDB([("open",4,latest),("completed",2,latest)])
    result=AnalyticsRepository(db).status_breakdown(OfficeTask,None)
    assert result=={"total":6,"by_status":{"open":4,"completed":2},"latest_record_at":latest}
    assert db.calls==1

def test_empty_authorized_scope_returns_zero_without_query():
    db=FakeDB([]); result=AnalyticsRepository(db).status_breakdown(OfficeTask,())
    assert result=={"total":0,"by_status":{},"latest_record_at":None}
    assert db.calls==0
