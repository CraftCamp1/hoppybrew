import Database.Models as models


def build_guideline_payload(overrides=None):
    payload = {
        "block_heading": "Amber Ale",
        "circle_image": "http://example.com/image.png",
        "category": "Ale",
        "color": "Amber",
        "clarity": "Clear",
        "perceived_malt_and_aroma": "Malty aroma",
        "perceived_hop_and_aroma": "Balanced hops",
        "perceived_bitterness": "Moderate",
        "fermentation_characteristics": "Clean",
        "body": "Medium",
        "additional_notes": "Serve cold",
        "og": "1.050",
        "fg": "1.010",
        "abv": "5.5%",
        "ibu": "30",
        "ebc": "15",
    }
    if overrides:
        payload.update(overrides)
    return payload


def test_style_guideline_crud_flow(client, db_session):
    create_resp = client.post("/style-guidelines", json=build_guideline_payload())
    assert create_resp.status_code == 201, create_resp.text

    guideline = db_session.query(models.StyleGuidelines).one()
    guideline_id = guideline.id

    list_resp = client.get("/style-guidelines")
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1

    detail_resp = client.get(f"/style-guidelines/{guideline_id}")
    assert detail_resp.status_code == 200
    assert detail_resp.json()["category"] == "Ale"

    update_resp = client.put(
        f"/style-guidelines/{guideline_id}",
        json=build_guideline_payload({"category": "Updated"}),
    )
    assert update_resp.status_code == 200
    assert update_resp.json()["category"] == "Updated"

    delete_resp = client.delete(f"/style-guidelines/{guideline_id}")
    assert delete_resp.status_code == 204

    missing = client.get(f"/style-guidelines/{guideline_id}")
    assert missing.status_code == 404
    assert missing.json()["detail"] == "Style Guideline not found"


def test_style_guideline_not_found_returns_404(client):
    response = client.get("/style-guidelines/999")
    assert response.status_code == 404
    assert response.json()["detail"] == "Style Guideline not found"


# ---------------------------------------------------------------------------
# #440: a stored row with a NULL column must not take the endpoint down
# ---------------------------------------------------------------------------


def test_a_row_without_a_circle_image_is_listed_and_readable(client, db_session):
    """The scraper leaves ``circle_image`` NULL when the heading has no image.

    The read schema declared it ``str``, so one such row failed response
    validation and the whole list came back 500.
    """
    db_session.add(
        models.StyleGuidelines(
            block_heading="British Origin Ale Styles",
            circle_image=None,
            category="Ordinary Bitter",
        )
    )
    db_session.commit()
    row_id = db_session.query(models.StyleGuidelines).one().id

    listing = client.get("/style-guidelines")
    assert listing.status_code == 200, listing.text
    assert listing.json()[0]["circle_image"] is None
    assert listing.json()[0]["category"] == "Ordinary Bitter"

    detail = client.get(f"/style-guidelines/{row_id}")
    assert detail.status_code == 200, detail.text
    assert detail.json()["circle_image"] is None


def test_a_row_with_every_nullable_column_empty_is_still_listed(client, db_session):
    """Checked for the whole model, not only the column the issue names."""
    db_session.add(models.StyleGuidelines())
    db_session.add(models.StyleGuidelines(**build_guideline_payload()))
    db_session.commit()

    listing = client.get("/style-guidelines")

    assert listing.status_code == 200, listing.text
    rows = sorted(listing.json(), key=lambda row: row["id"])
    assert len(rows) == 2
    assert rows[0]["block_heading"] is None
    assert rows[0]["category"] is None
    assert rows[1]["category"] == "Ale"


def test_a_guideline_can_be_created_without_a_circle_image(client):
    payload = build_guideline_payload()
    del payload["circle_image"]

    response = client.post("/style-guidelines", json=payload)

    assert response.status_code == 201, response.text
    assert response.json()["circle_image"] is None


def test_a_create_still_has_to_name_its_heading_and_category(client):
    """Loosening the read side must not loosen what a create has to send."""
    for required in ("block_heading", "category"):
        payload = build_guideline_payload()
        del payload[required]
        response = client.post("/style-guidelines", json=payload)
        assert response.status_code == 422, (required, response.text)
