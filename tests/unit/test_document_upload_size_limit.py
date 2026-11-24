import asyncio

from app.core.request_size_limit import DocumentUploadSizeLimitMiddleware


def run_asgi(middleware, *, method="POST", path="/api/v1/documents/upload",
             headers=None, messages=None):
    sent = []
    app_called = {"value": False}
    pending = list(messages or [])

    async def receive():
        if pending:
            return pending.pop(0)
        return {"type": "http.disconnect"}

    async def send(message):
        sent.append(message)

    async def app(scope, receive, send):
        app_called["value"] = True

        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                break
            if message["type"] == "http.request" and not message.get("more_body", False):
                break

        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok", "more_body": False})

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": b"",
        "headers": headers or [],
        "server": ("testserver", 80),
        "client": ("127.0.0.1", 12345),
    }

    wrapped_app = DocumentUploadSizeLimitMiddleware(
        app,
        max_request_bytes=middleware.max_request_bytes,
    )
    asyncio.run(wrapped_app(scope, receive, send))
    status = next(
        message["status"]
        for message in sent
        if message["type"] == "http.response.start"
    )
    return status, app_called["value"], sent


def body_message(body, more_body=False):
    return {
        "type": "http.request",
        "body": body,
        "more_body": more_body,
    }


def test_rejects_content_length_over_limit_before_app():
    middleware = DocumentUploadSizeLimitMiddleware(
        lambda *args: None,
        max_request_bytes=10,
    )
    status, app_called, sent = run_asgi(
        middleware,
        headers=[(b"content-length", b"11")],
    )

    assert status == 413
    assert app_called is False
    assert b"exceeds" in sent[1]["body"]


def test_rejects_streamed_body_over_limit_without_content_length():
    middleware = DocumentUploadSizeLimitMiddleware(
        lambda *args: None,
        max_request_bytes=10,
    )
    status, app_called, _ = run_asgi(
        middleware,
        headers=[(b"content-type", b"multipart/form-data; boundary=test")],
        messages=[
            body_message(b"123456", more_body=True),
            body_message(b"78901", more_body=False),
        ],
    )

    assert status == 413
    assert app_called is True


def test_accepts_body_at_exact_limit():
    middleware = DocumentUploadSizeLimitMiddleware(
        lambda *args: None,
        max_request_bytes=10,
    )
    status, app_called, _ = run_asgi(
        middleware,
        messages=[body_message(b"1234567890")],
    )

    assert status == 200
    assert app_called is True


def test_does_not_limit_unrelated_api_route():
    middleware = DocumentUploadSizeLimitMiddleware(
        lambda *args: None,
        max_request_bytes=10,
    )
    status, app_called, _ = run_asgi(
        middleware,
        path="/api/v1/users",
        headers=[(b"content-length", b"11")],
    )

    assert status == 200
    assert app_called is True


def test_does_not_limit_get_request():
    middleware = DocumentUploadSizeLimitMiddleware(
        lambda *args: None,
        max_request_bytes=10,
    )
    status, app_called, _ = run_asgi(
        middleware,
        method="GET",
        headers=[(b"content-length", b"11")],
    )

    assert status == 200
    assert app_called is True


def test_limits_document_version_upload_route():
    middleware = DocumentUploadSizeLimitMiddleware(
        lambda *args: None,
        max_request_bytes=10,
    )
    status, app_called, _ = run_asgi(
        middleware,
        path="/api/v1/documents/12345678-1234-1234-1234-123456789abc/versions",
        headers=[(b"content-length", b"11")],
    )

    assert status == 413
    assert app_called is False


def test_rejects_conflicting_content_length_headers():
    middleware = DocumentUploadSizeLimitMiddleware(
        lambda *args: None,
        max_request_bytes=10,
    )
    status, app_called, _ = run_asgi(
        middleware,
        headers=[
            (b"content-length", b"5"),
            (b"content-length", b"11"),
        ],
    )

    assert status == 400
    assert app_called is False


def test_rejects_invalid_content_length_header():
    middleware = DocumentUploadSizeLimitMiddleware(
        lambda *args: None,
        max_request_bytes=10,
    )
    status, app_called, _ = run_asgi(
        middleware,
        headers=[(b"content-length", b"invalid")],
    )

    assert status == 400
    assert app_called is False





def test_does_not_send_second_response_start_after_response_started():
    sent = []
    pending = [
        body_message(b"12345678901", more_body=False),
    ]

    async def receive():
        if pending:
            return pending.pop(0)
        return {"type": "http.disconnect"}

    async def send(message):
        sent.append(message)

    async def app(scope, receive, send):
        await send({
            "type": "http.response.start",
            "status": 201,
            "headers": [],
        })

        await receive()

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/api/v1/documents/upload",
        "raw_path": b"/api/v1/documents/upload",
        "query_string": b"",
        "headers": [],
        "server": ("testserver", 80),
        "client": ("127.0.0.1", 12345),
    }

    middleware = DocumentUploadSizeLimitMiddleware(
        app,
        max_request_bytes=10,
    )

    asyncio.run(middleware(scope, receive, send))

    response_starts = [
        message for message in sent
        if message["type"] == "http.response.start"
    ]
    response_bodies = [
        message for message in sent
        if message["type"] == "http.response.body"
    ]

    assert len(response_starts) == 1
    assert response_starts[0]["status"] == 201
    assert response_bodies[-1]["body"] == b""
    assert response_bodies[-1]["more_body"] is False
