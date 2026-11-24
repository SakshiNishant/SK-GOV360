from __future__ import annotations

import re
from collections.abc import Awaitable, Callable

from starlette.types import ASGIApp, Message, Receive, Scope, Send


MAX_DOCUMENT_REQUEST_BYTES = 26 * 1024 * 1024

_DOCUMENT_VERSION_PATH = re.compile(
    r"^/api/v1/documents/"
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{12}/versions$"
)


class _RequestBodyTooLarge(Exception):
    pass


class DocumentUploadSizeLimitMiddleware:
    """Limit complete multipart request bodies for document upload routes."""

    def __init__(
        self,
        app: ASGIApp,
        max_request_bytes: int = MAX_DOCUMENT_REQUEST_BYTES,
    ) -> None:
        if max_request_bytes <= 0:
            raise ValueError("max_request_bytes must be positive")

        self.app = app
        self.max_request_bytes = max_request_bytes

    @staticmethod
    def _is_limited_request(scope: Scope) -> bool:
        if scope.get("type") != "http":
            return False

        if scope.get("method", "").upper() != "POST":
            return False

        path = scope.get("path", "")

        return (
            path == "/api/v1/documents/upload"
            or _DOCUMENT_VERSION_PATH.fullmatch(path) is not None
        )

    async def _send_error(
        self,
        scope: Scope,
        send: Send,
        *,
        status_code: int,
        detail: str,
    ) -> None:
        body = (
            '{"detail":"' + detail.replace('"', '\\"') + '"}'
        ).encode("utf-8")

        await send(
            {
                "type": "http.response.start",
                "status": status_code,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode("ascii")),
                    (b"cache-control", b"private, no-store"),
                ],
            }
        )
        await send(
            {
                "type": "http.response.body",
                "body": body,
                "more_body": False,
            }
        )

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        if not self._is_limited_request(scope):
            await self.app(scope, receive, send)
            return

        content_lengths = [
            value.strip()
            for name, value in scope.get("headers", [])
            if name.lower() == b"content-length"
        ]

        if len(set(content_lengths)) > 1:
            await self._send_error(
                scope,
                send,
                status_code=400,
                detail="Conflicting Content-Length headers.",
            )
            return

        if content_lengths:
            try:
                declared_length = int(content_lengths[0])
            except (TypeError, ValueError):
                await self._send_error(
                    scope,
                    send,
                    status_code=400,
                    detail="Invalid Content-Length header.",
                )
                return

            if declared_length < 0:
                await self._send_error(
                    scope,
                    send,
                    status_code=400,
                    detail="Invalid Content-Length header.",
                )
                return

            if declared_length > self.max_request_bytes:
                await self._send_error(
                    scope,
                    send,
                    status_code=413,
                    detail="Document upload request exceeds the allowed size.",
                )
                return

        received_bytes = 0
        response_started = False
        response_complete = False

        async def tracked_send(message: Message) -> None:
            nonlocal response_started, response_complete

            message_type = message["type"]

            if message_type == "http.response.start":
                response_started = True

            await send(message)

            if (
                message_type == "http.response.body"
                and not message.get("more_body", False)
            ):
                response_complete = True

        async def limited_receive() -> Message:
            nonlocal received_bytes

            message = await receive()

            if message["type"] == "http.request":
                received_bytes += len(message.get("body", b""))

                if received_bytes > self.max_request_bytes:
                    raise _RequestBodyTooLarge

            return message

        try:
            await self.app(scope, limited_receive, tracked_send)
        except _RequestBodyTooLarge:
            if not response_started:
                await self._send_error(
                    scope,
                    send,
                    status_code=413,
                    detail="Document upload request exceeds the allowed size.",
                )
                return

            # ASGI does not permit a second response.start.
            # If a response has started but is incomplete, close its body.
            if not response_complete:
                await send(
                    {
                        "type": "http.response.body",
                        "body": b"",
                        "more_body": False,
                    }
                )
