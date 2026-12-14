"""Route-registration guards for the ingredient CRUD refactor (issue #234).

The refactor collapsed the 12 near-identical recipe-ingredient handlers into one
parametrized set and merged the ``inventory_*`` modules back into their base
files, wiring every router explicitly in ``api/router.py``. These tests assert no
route was dropped in the process and that the inventory routes are registered
without relying on package ``__init__`` import side effects.
"""

from main import app

_SEGMENTS = ("hops", "fermentables", "yeasts", "miscs")
# Inventory item routes (GET, PUT, DELETE) use a per-type path parameter name (#233).
_ITEM_PARAM = {
    "hops": "hop_id",
    "fermentables": "fermentable_id",
    "yeasts": "yeast_id",
    "miscs": "misc_id",
}


def _paths():
    return app.openapi()["paths"]


def test_recipe_ingredient_crud_routes_present():
    """All four ingredient types keep their add/update/delete routes."""
    paths = _paths()
    for segment in _SEGMENTS:
        collection = f"/api/recipes/{{recipe_id}}/ingredients/{segment}"
        item = collection + "/{ingredient_id}"
        assert collection in paths, f"missing {collection}"
        assert "post" in paths[collection], f"missing POST {collection}"
        assert item in paths, f"missing {item}"
        assert "put" in paths[item], f"missing PUT {item}"
        assert "delete" in paths[item], f"missing DELETE {item}"


def test_inventory_routes_present():
    """Merging inventory_* into the base modules kept every inventory route."""
    paths = _paths()
    for segment in _SEGMENTS:
        collection = f"/api/inventory/{segment}"
        by_id = collection + "/{" + _ITEM_PARAM[segment] + "}"
        assert "get" in paths[collection], f"missing GET {collection}"
        assert "post" in paths[collection], f"missing POST {collection}"
        assert "get" in paths[by_id], f"missing GET {by_id}"
        assert "put" in paths[by_id], f"missing PUT {by_id}"
        assert "delete" in paths[by_id], f"missing DELETE {by_id}"


def test_inventory_modules_no_longer_side_effect_wired():
    """The old inventory_* endpoint modules are gone; base modules own the routes."""
    import api.endpoints as endpoints

    for name in (
        "inventory_hops",
        "inventory_fermentables",
        "inventory_miscs",
        "inventory_yeasts",
    ):
        assert not hasattr(endpoints, name), f"{name} should have been merged away"


def test_the_api_is_mounted_under_api_and_nowhere_else():
    """#378: one address per endpoint.

    The router used to be included twice, bare and under ``/api``, so every
    endpoint had two URLs and ``/recipes``, ``/batches``, ``/settings``,
    ``/suppliers`` and ``/references`` were API routes
    *and* SPA pages. What is left outside ``/api`` is the heartbeat and the
    health probe -- the second because the container healthcheck and the
    post-deploy check read it there.
    """
    from fastapi.routing import APIRoute

    paths = [route.path for route in app.routes if isinstance(route, APIRoute)]
    assert {path for path in paths if not path.startswith("/api/")} == {"/", "/health"}
    # A router that spells "/api" itself would now be served at /api/api/...
    assert [path for path in paths if path.startswith("/api/api")] == []


def test_the_two_urls_that_only_worked_through_the_root_mount_still_resolve():
    """The Log page and the ingredient library call ``/api/logs`` and
    ``/api/library/...``. Both routers used to spell ``/api`` themselves, so
    those URLs were answered by the *root* mount; the ``/api`` mount served
    them at ``/api/api/...``. Removing the root mount without respelling them
    would have taken both pages down.
    """
    paths = _paths()
    assert "get" in paths["/api/logs"]
    for kind in ("suppliers", "fermentables", "hops", "yeasts", "miscs"):
        assert "get" in paths[f"/api/library/{kind}"], kind
    assert "post" in paths["/api/library/price-history"]
