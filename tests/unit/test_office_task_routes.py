from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy.exc import SQLAlchemyError

from app.api.routes import office_tasks as routes
from app.schemas.office_task_follow_up import OfficeTaskFollowUpCreate


class FakeDB:
    def __init__(self):
        self.commits = 0
        self.rollbacks = 0
        self.flushes = 0

    def flush(self):
        self.flushes += 1

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


def make_task():
    return SimpleNamespace(
        id=uuid4(), constituency_id=uuid4(), area_id=None,
        department_id=uuid4(), office_id=None, status="open",
    )


def make_actor():
    return SimpleNamespace(id=uuid4())


def make_request():
    return SimpleNamespace(
        client=None, state=SimpleNamespace(request_id="route-test"), headers={},
    )


def test_list_follow_ups_requires_task_scope_and_maps_storage_error(monkeypatch):
    task = make_task()
    actor = make_actor()

    class Service:
        def get(self, task_id):
            return task

        def follow_ups(self, task_id):
            raise SQLAlchemyError("table missing")

    scope_calls = []
    monkeypatch.setattr(routes, "_require_task_scope", lambda *args: scope_calls.append(args))
    with pytest.raises(HTTPException) as error:
        routes.list_task_follow_ups(task.id, Service(), actor, object())

    assert error.value.status_code == 503
    assert scope_calls and scope_calls[0][0] is task


def test_create_follow_up_commits_and_audits_only_reference_metadata(monkeypatch):
    task = make_task()
    actor = make_actor()
    due_at = datetime(2032, 4, 5, 9, 0, tzinfo=timezone.utc)
    follow_up = SimpleNamespace(id=uuid4(), due_at=due_at, assigned_to_id=None)

    class Service:
        def get(self, task_id):
            return task

        def create_follow_up(self, actual_task, payload, actor_id):
            assert actual_task is task
            assert actor_id == actor.id
            return follow_up

    db = FakeDB()
    audit = {}
    monkeypatch.setattr(routes, "_require_task_scope", lambda *args: None)
    monkeypatch.setattr(routes, "_audit", lambda *args, **kwargs: audit.update(kwargs))
    result = routes.create_task_follow_up(
        task.id, OfficeTaskFollowUpCreate(due_at=due_at), make_request(),
        db, Service(), actor, object(),
    )

    assert result is follow_up
    assert db.flushes == 1 and db.commits == 1 and db.rollbacks == 0
    assert audit["after"] == {
        "follow_up_id": str(follow_up.id),
        "due_at": due_at.isoformat(),
        "assigned_to_id": None,
    }


def test_create_follow_up_rolls_back_and_returns_503_for_missing_storage(monkeypatch):
    task = make_task()
    actor = make_actor()

    class Service:
        def get(self, task_id):
            return task

        def create_follow_up(self, *args):
            raise SQLAlchemyError("relation does not exist")

    db = FakeDB()
    monkeypatch.setattr(routes, "_require_task_scope", lambda *args: None)
    with pytest.raises(HTTPException) as error:
        routes.create_task_follow_up(
            task.id,
            OfficeTaskFollowUpCreate(due_at=datetime(2032, 4, 5, tzinfo=timezone.utc)),
            make_request(), db, Service(), actor, object(),
        )

    assert error.value.status_code == 503
    assert db.rollbacks == 1 and db.commits == 0


def test_list_task_grievances_filters_each_case_by_independent_scope(monkeypatch):
    task = make_task()
    actor = make_actor()
    allowed_id, denied_id = uuid4(), uuid4()
    links = [SimpleNamespace(grievance_id=allowed_id), SimpleNamespace(grievance_id=denied_id)]
    cases = {
        allowed_id: SimpleNamespace(id=allowed_id),
        denied_id: SimpleNamespace(id=denied_id),
    }

    class Repository:
        def get_grievance(self, grievance_id):
            return cases[grievance_id]

    class Service:
        repository = Repository()

        def get(self, task_id):
            return task

        def grievance_links(self, task_id):
            return links

    checked = []

    def check_scope(grievance, user, resolver):
        checked.append(grievance.id)
        if grievance.id == denied_id:
            raise HTTPException(status_code=403, detail="denied")

    monkeypatch.setattr(routes, "_require_task_scope", lambda *args: None)
    monkeypatch.setattr(routes, "_require_grievance_link_scope", check_scope)
    result = routes.list_task_grievances(task.id, Service(), actor, actor, object())

    assert result == [links[0]]
    assert checked == [allowed_id, denied_id]


def test_link_grievance_rejects_case_scope_before_writing(monkeypatch):
    task = make_task()
    actor = make_actor()
    grievance_id = uuid4()
    grievance = SimpleNamespace(id=grievance_id)

    class Repository:
        def get_grievance(self, actual_id):
            return grievance if actual_id == grievance_id else None

    class Service:
        repository = Repository()

        def get(self, task_id):
            return task

        def link_grievance(self, *args):
            pytest.fail("must not write a cross-scope grievance link")

    monkeypatch.setattr(routes, "_require_task_scope", lambda *args: None)

    def deny(*args):
        raise HTTPException(status_code=403, detail="scope denied")

    monkeypatch.setattr(routes, "_require_grievance_link_scope", deny)
    with pytest.raises(HTTPException) as error:
        routes.link_task_grievance(
            task.id, grievance_id, make_request(), FakeDB(), Service(), actor, actor, object(),
        )
    assert error.value.status_code == 403


def test_link_grievance_audits_and_commits_reference_only(monkeypatch):
    task = make_task()
    actor = make_actor()
    grievance_id = uuid4()
    grievance = SimpleNamespace(id=grievance_id)
    link = SimpleNamespace(task_id=task.id, grievance_id=grievance_id)

    class Repository:
        def get_grievance(self, actual_id):
            return grievance

    class Service:
        repository = Repository()

        def get(self, task_id):
            return task

        def link_grievance(self, actual_task, actual_id, actor_id):
            assert actual_task is task and actual_id == grievance_id and actor_id == actor.id
            return link

    db = FakeDB()
    audit = {}
    monkeypatch.setattr(routes, "_require_task_scope", lambda *args: None)
    monkeypatch.setattr(routes, "_require_grievance_link_scope", lambda *args: None)
    monkeypatch.setattr(routes, "_audit", lambda *args, **kwargs: audit.update(kwargs))
    result = routes.link_task_grievance(
        task.id, grievance_id, make_request(), db, Service(), actor, actor, object(),
    )

    assert result is link
    assert db.flushes == 1 and db.commits == 1 and db.rollbacks == 0
    assert audit["after"] == {"grievance_id": str(grievance_id)}


def test_link_grievance_returns_404_for_missing_case(monkeypatch):
    task = make_task()
    actor = make_actor()

    class Repository:
        def get_grievance(self, grievance_id):
            return None

    class Service:
        repository = Repository()

        def get(self, task_id):
            return task

    monkeypatch.setattr(routes, "_require_task_scope", lambda *args: None)
    with pytest.raises(HTTPException) as error:
        routes.link_task_grievance(
            task.id, uuid4(), make_request(), FakeDB(), Service(), actor, actor, object(),
        )
    assert error.value.status_code == 404


def test_update_follow_up_commits_terminal_state_and_audits(monkeypatch):
    from app.schemas.office_task_follow_up import OfficeTaskFollowUpUpdate

    task = make_task()
    actor = make_actor()
    follow_up = SimpleNamespace(id=uuid4(), status="completed")

    class Service:
        def get(self, task_id):
            return task

        def update_follow_up(self, task_id, follow_up_id, payload):
            assert task_id == task.id
            assert follow_up_id == follow_up.id
            assert payload.status == "completed"
            return follow_up

    db = FakeDB()
    audit = {}
    monkeypatch.setattr(routes, "_require_task_scope", lambda *args: None)
    monkeypatch.setattr(routes, "_audit", lambda *args, **kwargs: audit.update(kwargs))
    result = routes.update_task_follow_up(
        task.id, follow_up.id, OfficeTaskFollowUpUpdate(status="completed"),
        make_request(), db, Service(), actor, object(),
    )

    assert result is follow_up
    assert db.commits == 1 and db.rollbacks == 0
    assert audit["after"] == {"follow_up_id": str(follow_up.id), "status": "completed"}


def test_update_follow_up_rolls_back_and_returns_503_on_storage_failure(monkeypatch):
    from app.schemas.office_task_follow_up import OfficeTaskFollowUpUpdate

    task = make_task()
    actor = make_actor()

    class Service:
        def get(self, task_id):
            return task

        def update_follow_up(self, *args):
            raise SQLAlchemyError("storage unavailable")

    db = FakeDB()
    monkeypatch.setattr(routes, "_require_task_scope", lambda *args: None)
    with pytest.raises(HTTPException) as error:
        routes.update_task_follow_up(
            task.id, uuid4(), OfficeTaskFollowUpUpdate(status="cancelled"),
            make_request(), db, Service(), actor, object(),
        )

    assert error.value.status_code == 503
    assert db.rollbacks == 1 and db.commits == 0


def test_unlink_grievance_checks_case_scope_before_removal(monkeypatch):
    task = make_task()
    actor = make_actor()
    grievance_id = uuid4()
    grievance = SimpleNamespace(id=grievance_id)

    class Repository:
        def get_grievance(self, actual_id):
            return grievance

    class Service:
        repository = Repository()

        def get(self, task_id):
            return task

        def unlink_grievance(self, *args):
            pytest.fail("must not unlink a case outside the actor's scope")

    monkeypatch.setattr(routes, "_require_task_scope", lambda *args: None)
    monkeypatch.setattr(
        routes, "_require_grievance_link_scope",
        lambda *args: (_ for _ in ()).throw(HTTPException(status_code=403, detail="denied")),
    )
    with pytest.raises(HTTPException) as error:
        routes.unlink_task_grievance(
            task.id, grievance_id, make_request(), FakeDB(), Service(), actor, actor, object(),
        )
    assert error.value.status_code == 403
