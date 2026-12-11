from types import SimpleNamespace

from fastapi import APIRouter, FastAPI, UploadFile
from fastapi.testclient import TestClient

from app.documents.http import MULTIPART_ALLOWANCE, DocumentRoute


def make_client() -> TestClient:
    app = FastAPI()
    app.state.settings = SimpleNamespace(max_document_bytes=1024)
    router = APIRouter(prefix="/api/v1", route_class=DocumentRoute)

    @router.post("/documents")
    def upload(file: UploadFile) -> dict[str, str | None]:
        return {"name": file.filename}

    app.include_router(router)
    return TestClient(app, base_url="http://127.0.0.1:5173")


def test_local_browser_and_cli_requests_are_allowed() -> None:
    with make_client() as client:
        response = client.post(
            "/api/v1/documents",
            files={"file": ("sample.txt", b"hello")},
            headers={"origin": "http://127.0.0.1:5173"},
        )
        assert response.json() == {"name": "sample.txt"}
        assert (
            client.post(
                "/api/v1/documents", files={"file": ("cli.txt", b"hello")}
            ).status_code
            == 200
        )


def test_untrusted_browser_origins_and_hostnames_are_rejected() -> None:
    with make_client() as client:
        for headers in (
            {"origin": "https://untrusted.example"},
            {"host": "untrusted.example"},
        ):
            assert (
                client.post(
                    "/api/v1/documents",
                    files={"file": ("sample.txt", b"hello")},
                    headers=headers,
                ).status_code
                == 403
            )


def test_upload_envelope_is_bounded_with_and_without_content_length() -> None:
    with make_client() as client:
        over_limit = b"x" * (MULTIPART_ALLOWANCE + 1025)
        response = client.post(
            "/api/v1/documents", files={"file": ("large.txt", over_limit)}
        )
        assert response.status_code == 413

        def parts():
            yield (
                b'--test\r\nContent-Disposition: form-data; name="file"; '
                b'filename="x.txt"\r\n\r\n'
            )
            yield over_limit
            yield b"\r\n--test--\r\n"

        response = client.post(
            "/api/v1/documents",
            content=parts(),
            headers={"content-type": "multipart/form-data; boundary=test"},
        )
        assert response.status_code == 413
        assert response.json()["detail"]["code"] == "document_too_large"
