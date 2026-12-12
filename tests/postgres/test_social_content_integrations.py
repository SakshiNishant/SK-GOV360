from uuid import uuid4

from sqlalchemy import select

from app import main
from app.core.dependencies import get_current_user
from app.models import AuditLog, ContentApproval, ContentDraft, ContentVersion, User, UserRole


def test_social_content_immutable_versions_and_reviewer_separation(
    postgres_client,
    postgres_context,
):
    db = postgres_context["db"]
    reviewer = postgres_context["admin_user"]
    role = postgres_context["super_admin_role"]

    author = User(
        full_name="PostgreSQL Content Author",
        username=f"pg_content_author_{uuid4().hex}",
        password_hash="not-a-real-password-hash",
        is_active=True,
        is_super_admin=False,
    )
    db.add(author)
    db.flush()
    db.add(UserRole(user_id=author.id, role_id=role.id))
    db.commit()

    suffix = uuid4().hex[:16].upper()
    constituency_response = postgres_client.post(
        "/api/v1/constituencies",
        json={
            "name": "PostgreSQL Social Content Constituency",
            "code": f"SC{suffix}",
            "district": "Nashik",
            "state": "Maharashtra",
        },
    )
    assert constituency_response.status_code == 201, constituency_response.text
    constituency_id = constituency_response.json()["id"]

    main.app.dependency_overrides[get_current_user] = lambda: author
    try:
        create_response = postgres_client.post(
            "/api/v1/content",
            json={
                "title": "Water supply update",
                "content_type": "post",
                "platform": "facebook",
                "language": "mr",
                "constituency_id": constituency_id,
                "body": "पहिला मसुदा — अधिकृत माहिती पडताळल्यानंतर प्रसिद्धीसाठी.",
            },
        )
        assert create_response.status_code == 201, create_response.text
        draft_id = create_response.json()["id"]
        assert create_response.json()["status"] == "draft"
        assert create_response.json()["current_version"] == 1

        revise_response = postgres_client.patch(
            f"/api/v1/content/{draft_id}",
            json={
                "title": "Verified water supply update",
                "body": "दुसरी आवृत्ती — पडताळलेली माहिती आणि नागरिकांसाठी सूचना.",
            },
        )
        assert revise_response.status_code == 200, revise_response.text
        assert revise_response.json()["current_version"] == 2

        submit_response = postgres_client.post(f"/api/v1/content/{draft_id}/submit")
        assert submit_response.status_code == 200, submit_response.text
        assert submit_response.json()["status"] == "in_review"

        second_create = postgres_client.post(
            "/api/v1/content",
            json={
                "title": "Second author-only approval test",
                "content_type": "story",
                "platform": "instagram",
                "language": "en",
                "constituency_id": constituency_id,
                "body": "A separate draft to verify author and reviewer separation.",
            },
        )
        assert second_create.status_code == 201, second_create.text
        second_draft_id = second_create.json()["id"]
        second_submit = postgres_client.post(
            f"/api/v1/content/{second_draft_id}/submit"
        )
        assert second_submit.status_code == 200, second_submit.text

        main.app.dependency_overrides[get_current_user] = lambda: author
        self_review = postgres_client.post(
            f"/api/v1/content/{second_draft_id}/review",
            json={
                "decision": "approved",
                "rationale": "The author cannot approve their own submitted version.",
            },
        )
        assert self_review.status_code == 403
    finally:
        main.app.dependency_overrides[get_current_user] = lambda: reviewer

    review_response = postgres_client.post(
        f"/api/v1/content/{draft_id}/review",
        json={
            "decision": "approved",
            "rationale": "Reviewed the exact current version and approved its publication readiness.",
        },
    )
    assert review_response.status_code == 200, review_response.text
    assert review_response.json()["status"] == "approved"
    assert review_response.json()["approved_version"] == 2

    versions_response = postgres_client.get(f"/api/v1/content/{draft_id}/versions")
    assert versions_response.status_code == 200, versions_response.text
    versions = versions_response.json()
    assert [item["version"] for item in versions] == [2, 1]
    assert versions[0]["body"] != versions[1]["body"]
    assert all(item["created_by_id"] == str(author.id) for item in versions)

    approvals_response = postgres_client.get(f"/api/v1/content/{draft_id}/approvals")
    assert approvals_response.status_code == 200, approvals_response.text
    assert len(approvals_response.json()) == 1
    assert approvals_response.json()[0]["version"] == 2
    assert approvals_response.json()[0]["decision"] == "approved"
    assert approvals_response.json()[0]["reviewed_by_id"] == str(reviewer.id)

    main.app.dependency_overrides[get_current_user] = lambda: author
    immutable_revision = postgres_client.patch(
        f"/api/v1/content/{draft_id}",
        json={"body": "An approved version must not be changed in place."},
    )
    main.app.dependency_overrides[get_current_user] = lambda: reviewer
    assert immutable_revision.status_code == 409

    draft = db.get(ContentDraft, draft_id)
    assert draft is not None
    assert draft.status == "approved"
    assert draft.current_version == 2
    assert draft.approved_version == 2

    version_rows = db.scalars(
        select(ContentVersion).where(ContentVersion.draft_id == draft_id)
    ).all()
    assert len(version_rows) == 2

    approval_rows = db.scalars(
        select(ContentApproval).where(ContentApproval.draft_id == draft_id)
    ).all()
    assert len(approval_rows) == 1
    assert approval_rows[0].reviewed_by_id == reviewer.id

    actions = set(
        db.scalars(
            select(AuditLog.action).where(
                AuditLog.target_id == draft_id,
                AuditLog.event_category == "CONTENT_APPROVAL",
            )
        ).all()
    )
    assert {
        "CONTENT_DRAFT_CREATED",
        "CONTENT_DRAFT_VERSION_CREATED",
        "CONTENT_SUBMITTED_FOR_REVIEW",
        "CONTENT_REVIEW_RECORDED",
    }.issubset(actions)
