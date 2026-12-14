"""The Brewfather importer stores no recipe photo it cannot show (GitHub #382).

A Brewfather export's ``img`` is not a picture or a URL. On the self-hosted
install all 30 non-empty values were storage paths of one shape,
``users/<uid>/images/recipes/<recipe id>/<image id>.jpeg``, which name a file in
Brewfather's own storage and resolve to nothing here. The importer copied them
into ``recipes.image_url``, so every one of those recipes claimed a photo and
the browser asked for it and got a 404.

The frontend has refused such a path since #420. These tests pin the other
end: the importer now keeps ``img`` only when it is an absolute ``http(s)://``
URL, and stores NULL otherwise, for both a recipe and the recipe snapshot a
batch carries.
"""

import io
import json

import pytest

import Database.Models as models
from modules.brewfather_importer import _image_url

# The shape of every live value, with the ids replaced.
STORAGE_PATH = "users/AbCdEf0123456789AbCdEf012345/images/recipes/rec0123456789/img0123456789.jpeg"


def _export(recipes=(), batches=()):
    return {
        "_type": "Brewfather_Export_User_1",
        "data": {
            "inventory": {"fermentables": [], "hops": [], "yeasts": [], "miscs": []},
            "profiles": {},
            "recipes": list(recipes),
            "batches": list(batches),
        },
    }


def _import(client, export):
    payload = json.dumps(export).encode("utf-8")
    files = {"file": ("export.json", io.BytesIO(payload), "application/json")}
    response = client.post("/imports/brewfather", files=files)
    assert response.status_code == 200, response.text
    return response.json()["stats"]


def _recipe(img, **overrides):
    recipe = {"_id": "rec0123456789", "name": "Citrus IPA", "batchSize": 20}
    if img is not ...:
        recipe["img"] = img
    recipe.update(overrides)
    return recipe


def test_a_brewfather_storage_path_is_not_stored(client, db_session):
    _import(client, _export(recipes=[_recipe(STORAGE_PATH)]))

    recipe = db_session.query(models.Recipes).filter_by(is_batch=False).one()
    assert recipe.name == "Citrus IPA"
    assert recipe.image_url is None


def test_the_batch_snapshot_does_not_store_it_either(client, db_session):
    """18 of the 30 live paths sit on batch snapshots, not on recipes."""
    stats = _import(
        client,
        _export(
            recipes=[_recipe(STORAGE_PATH)],
            batches=[
                {
                    "_id": "batch-1",
                    "name": "Citrus IPA #1",
                    "batchNo": 1,
                    "status": "Completed",
                    "recipe": _recipe(STORAGE_PATH),
                }
            ],
        ),
    )

    assert stats["recipes"] == 1
    assert stats["snapshot_recipes"] == 1
    rows = db_session.query(models.Recipes).all()
    assert {r.is_batch for r in rows} == {True, False}
    assert [r.image_url for r in rows] == [None, None]


def test_an_absolute_url_is_kept(client, db_session):
    """The one shape a browser can fetch as it stands."""
    url = "https://example.com/photos/citrus-ipa.jpeg"
    _import(client, _export(recipes=[_recipe(url)]))

    recipe = db_session.query(models.Recipes).filter_by(is_batch=False).one()
    assert recipe.image_url == url


@pytest.mark.parametrize(
    "img, expected",
    [
        pytest.param(STORAGE_PATH, None, id="brewfather storage path"),
        pytest.param("  " + STORAGE_PATH + "  ", None, id="padded storage path"),
        pytest.param("/" + STORAGE_PATH, None, id="root-relative storage path"),
        pytest.param("images/photo.png", None, id="other relative path"),
        pytest.param("gs://bucket/" + STORAGE_PATH, None, id="non-http scheme"),
        pytest.param("", None, id="empty"),
        pytest.param("   ", None, id="blank"),
        pytest.param(None, None, id="null"),
        pytest.param(
            "https://example.com/a.jpg", "https://example.com/a.jpg", id="https"
        ),
        pytest.param(
            " HTTP://example.com/a.jpg ", "HTTP://example.com/a.jpg", id="http, padded"
        ),
    ],
)
def test_image_url_keeps_only_an_absolute_http_url(img, expected):
    assert _image_url(img) == expected


def test_a_recipe_without_img_still_imports(client, db_session):
    _import(client, _export(recipes=[_recipe(...)]))

    recipe = db_session.query(models.Recipes).filter_by(is_batch=False).one()
    assert recipe.image_url is None
