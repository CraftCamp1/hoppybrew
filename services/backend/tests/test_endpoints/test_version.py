"""Tests for the version single-source-of-truth + endpoint (issue #131)."""

from pathlib import Path

from app_version import get_version


def test_version_endpoint_reports_canonical_version(client):
    resp = client.get("/version")
    assert resp.status_code == 200
    body = resp.json()
    assert body["version"] == get_version()
    assert body["version"] != "0.0.0"
    assert "git_sha" in body
    assert "build_date" in body


def test_backend_version_matches_root_version():
    """services/backend/VERSION must equal the canonical root VERSION."""
    backend_dir = Path(__file__).resolve().parents[2]  # services/backend
    repo_root = backend_dir.parents[1]  # repo root
    backend_version = (backend_dir / "VERSION").read_text(encoding="utf-8").strip()
    root_version = (repo_root / "VERSION").read_text(encoding="utf-8").strip()
    assert backend_version == root_version


def test_app_version_used_by_openapi(root_client):
    """The FastAPI app should advertise the single-source version, not 1.0.0."""
    schema = root_client.get("/openapi.json").json()
    assert schema["info"]["version"] == get_version()
