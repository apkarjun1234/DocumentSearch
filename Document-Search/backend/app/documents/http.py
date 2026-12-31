from collections.abc import Awaitable, Callable

from fastapi import HTTPException, Request, Response
from fastapi.routing import APIRoute
from starlette.types import Message

LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
MULTIPART_ALLOWANCE = 64 * 1024


def error(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status, detail={"code": code, "message": message})


class DocumentRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Awaitable[Response]]:
        handler = super().get_route_handler()
        is_upload = self.path == "/api/v1/documents" and "POST" in self.methods

        async def checked(request: Request) -> Response:
            if request.url.hostname not in LOOPBACK_HOSTS:
                raise error(
                    403, "untrusted_host", "Use a local address for the library."
                )
            origin = request.headers.get("origin")
            if (
                origin is not None
                and origin != f"{request.url.scheme}://{request.url.netloc}"
            ):
                raise error(
                    403, "untrusted_origin", "Open the library from its local address."
                )
            if not is_upload:
                return await handler(request)

            limit = request.app.state.settings.max_document_bytes + MULTIPART_ALLOWANCE
            too_large = error(
                413,
                "document_too_large",
                "The upload exceeds the configured size limit.",
            )
            length = request.headers.get("content-length")
            if length is not None and (not length.isascii() or not length.isdecimal()):
                raise error(400, "invalid_content_length", "Invalid upload length.")
            if length is not None and int(length) > limit:
                raise too_large

            received = 0

            async def bounded_receive() -> Message:
                nonlocal received
                message = await request.receive()
                if message["type"] == "http.request":
                    received += len(message.get("body", b""))
                    if received > limit:
                        raise too_large
                return message

            return await handler(Request(request.scope, receive=bounded_receive))

        async def audited(request: Request) -> Response:
            try:
                return await checked(request)
            except HTTPException as exc:
                path = request.url.path
                engine = getattr(request.app.state, "engine", None)
                if engine is not None and exc.status_code >= 400:
                    from app.audit.service import record_event

                    action = None
                    category = "document"
                    if path.startswith("/api/v1/documents/"):
                        if path.endswith("/preview"):
                            action = "preview"
                        elif path.endswith("/download"):
                            action = "download"
                        elif request.method == "DELETE":
                            action = "delete"
                    elif path.startswith("/api/v1/chat/") and request.method in {
                        "POST",
                        "DELETE",
                    }:
                        category, action = "chat", "request_failed"
                    if action:
                        record_event(
                            engine,
                            category=category,
                            action=action,
                            description=f"{category.title()} request failed",
                            status="failed",
                            details={"http_status": exc.status_code},
                        )
                raise

        return audited
