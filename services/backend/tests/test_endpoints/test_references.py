import io
import Database.Models as models


def mock_favicon_url(url):
    return "http://mock.local/favicon.ico"


def test_create_and_get_reference(client, monkeypatch):
    monkeypatch.setattr("api.endpoints.references.fetch_favicon", mock_favicon_url)
    payload = {
        "name": "Example Reference",
        "url": "http://example.com",
        "description": "Sample description",
        "category": "Docs",
    }
    create_resp = client.post("/references", json=payload)
    assert create_resp.status_code == 201, create_resp.text
    created = create_resp.json()

    assert created["favicon_url"] == "http://mock.local/favicon.ico"

    detail_resp = client.get(f"/references/{created['id']}")
    assert detail_resp.status_code == 200
    assert detail_resp.json()["name"] == "Example Reference"


def test_import_references_creates_records(client, db_session, monkeypatch):
    monkeypatch.setattr("api.endpoints.references.fetch_favicon", mock_favicon_url)
    xml_content = b"""
        <references>
            <reference>
                <name>Imported Ref</name>
                <url>http://imported.com</url>
                <description>Imported description</description>
                <category>Brew</category>
            </reference>
        </references>
    """
    files = {"file": ("refs.xml", io.BytesIO(xml_content), "application/xml")}

    response = client.post("/references/import", files=files)
    assert response.status_code == 200, response.text
    response_data = response.json()
    assert response_data["message"] == "References imported successfully"
    assert "imported_records" in response_data
    assert "skipped_records" in response_data

    stored = db_session.query(models.References).all()
    assert len(stored) == 1
    assert stored[0].name == "Imported Ref"
    assert stored[0].favicon_url == "http://mock.local/favicon.ico"


def test_export_references_returns_xml(client, monkeypatch):
    monkeypatch.setattr("api.endpoints.references.fetch_favicon", mock_favicon_url)
    client.post(
        "/references",
        json={
            "name": "Export Ref",
            "url": "http://export.com",
            "description": "Exportable",
            "category": "Docs",
        },
    )

    response = client.get("/references/export")
    assert response.status_code == 200
    assert (
        response.headers["Content-Disposition"] == "attachment; filename=references.xml"
    )

    xml_text = response.content.decode("utf-8")
    assert "<name>Export Ref</name>" in xml_text
    assert "<url>http://export.com</url>" in xml_text


def test_reference_not_found_returns_404(client):
    response = client.get("/references/9999")
    assert response.status_code == 404
    assert response.json()["detail"] == "Reference not found"


# ---------------------------------------------------------------------------
# #370: references.url is UNIQUE; a repeated URL is a 409, not a 500
# ---------------------------------------------------------------------------


def _reference(url, name="Water Chemistry Primer"):
    return {"name": name, "url": url, "description": "", "category": "Docs"}


def test_creating_a_reference_with_a_url_already_saved_is_a_conflict(
    client, db_session, monkeypatch
):
    monkeypatch.setattr("api.endpoints.references.fetch_favicon", mock_favicon_url)
    first = client.post("/references", json=_reference("http://dup.example"))
    assert first.status_code == 201, first.text

    second = client.post(
        "/references", json=_reference("http://dup.example", name="Same link again")
    )

    assert second.status_code == 409, second.text
    assert second.json()["detail"] == "A reference with this URL already exists."
    assert db_session.query(models.References).count() == 1


def test_a_refused_duplicate_leaves_the_session_usable(client, monkeypatch):
    """The rollback matters: the next write must succeed."""
    monkeypatch.setattr("api.endpoints.references.fetch_favicon", mock_favicon_url)
    client.post("/references", json=_reference("http://dup.example"))
    refused = client.post("/references", json=_reference("http://dup.example"))
    assert refused.status_code == 409, refused.text

    after = client.post("/references", json=_reference("http://other.example"))
    assert after.status_code == 201, after.text


def test_updating_a_reference_onto_another_ones_url_is_a_conflict(
    client, db_session, monkeypatch
):
    monkeypatch.setattr("api.endpoints.references.fetch_favicon", mock_favicon_url)
    client.post("/references", json=_reference("http://one.example"))
    second = client.post("/references", json=_reference("http://two.example")).json()

    response = client.put(
        f"/references/{second['id']}", json=_reference("http://one.example")
    )

    assert response.status_code == 409, response.text
    assert response.json()["detail"] == "A reference with this URL already exists."
    stored = db_session.get(models.References, second["id"])
    assert stored.url == "http://two.example"


def test_updating_a_reference_without_changing_its_url_still_works(client, monkeypatch):
    monkeypatch.setattr("api.endpoints.references.fetch_favicon", mock_favicon_url)
    created = client.post("/references", json=_reference("http://one.example")).json()

    response = client.put(
        f"/references/{created['id']}",
        json=_reference("http://one.example", name="Renamed"),
    )

    assert response.status_code == 200, response.text
    assert response.json()["name"] == "Renamed"


def test_import_skips_urls_already_saved_or_repeated_in_the_file(
    client, db_session, monkeypatch
):
    """One repeated URL used to fail the whole import at commit with a 500."""
    monkeypatch.setattr("api.endpoints.references.fetch_favicon", mock_favicon_url)
    client.post("/references", json=_reference("http://already.example"))
    xml_content = b"""
        <references>
            <reference><name>Already there</name><url>http://already.example</url></reference>
            <reference><name>New</name><url>http://new.example</url></reference>
            <reference><name>New again</name><url>http://new.example</url></reference>
        </references>
    """
    files = {"file": ("refs.xml", io.BytesIO(xml_content), "application/xml")}

    response = client.post("/references/import", files=files)

    assert response.status_code == 200, response.text
    assert response.json()["imported_records"] == 1
    assert response.json()["skipped_records"] == 2
    urls = sorted(row.url for row in db_session.query(models.References).all())
    assert urls == ["http://already.example", "http://new.example"]


def test_import_refuses_entity_declarations(client, db_session, monkeypatch):
    """The file is the user's: no entity expansion, answered as a bad file."""
    monkeypatch.setattr("api.endpoints.references.fetch_favicon", mock_favicon_url)
    xml_content = b"""<?xml version="1.0"?>
<!DOCTYPE references [<!ENTITY x "expanded">]>
<references><reference><name>&x;</name><url>http://x.example</url></reference></references>
"""
    files = {"file": ("refs.xml", io.BytesIO(xml_content), "application/xml")}

    response = client.post("/references/import", files=files)

    assert response.status_code == 400, response.text
    assert db_session.query(models.References).count() == 0


def test_favicon_lookup_never_fetches_an_internal_address(monkeypatch):
    """A reference URL pointing into the LAN is not fetched (SSRF, safe_fetch)."""
    import socket

    from api.endpoints.references import fetch_favicon
    from utils import safe_fetch

    def _resolve_private(host, port, *a, **k):
        return [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("192.168.1.1", port))]

    def _boom(*a, **k):  # pragma: no cover - must never be reached
        raise AssertionError("an internal address must not be fetched")

    monkeypatch.setattr(safe_fetch.socket, "getaddrinfo", _resolve_private)
    monkeypatch.setattr(safe_fetch, "_send", _boom)

    assert fetch_favicon("http://router.lan/admin") == (
        "http://www.google.com/s2/favicons?domain=router.lan"
    )
