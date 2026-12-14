"""The ingredient library service, called directly: no ``TestClient`` (#305).

``test_ingredient_library.py`` and the sweeps prove the ``/library`` routes
still answer the same; these pin the service functions themselves: the
filters of each list, the SRM that follows an EBC, soft and hard delete, the
price that is written through to the ingredient, the search across all four
types, and that a refusal is raised before anything is written.
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import event

from Database.Models.Ingredients.ingredient_library import (
    LibraryFermentable,
    LibraryHop,
    LibraryMisc,
    LibraryYeast,
    PriceHistory,
)
from Database.Schemas.ingredient_library import (
    LibraryFermentableCreate,
    LibraryFermentableUpdate,
    LibraryHopCreate,
    LibraryHopUpdate,
    LibraryMiscCreate,
    LibraryMiscUpdate,
    LibraryYeastCreate,
    LibraryYeastUpdate,
    PriceHistoryCreate,
)
from modules import ingredient_library_service as svc
from modules.colour import ebc_to_srm
from modules.ingredient_library_service import (
    FermentableNotFound,
    HopNotFound,
    IngredientLibraryError,
    MiscNotFound,
    UnknownIngredientType,
    YeastNotFound,
)


def _fermentable(db, name, **fields):
    return svc.create_fermentable(db, LibraryFermentableCreate(name=name, **fields))


def _hop(db, name, **fields):
    return svc.create_hop(db, LibraryHopCreate(name=name, **fields))


def _yeast(db, name, **fields):
    return svc.create_yeast(db, LibraryYeastCreate(name=name, **fields))


def _misc(db, name, **fields):
    return svc.create_misc(db, LibraryMiscCreate(name=name, **fields))


def _names(rows):
    return [row.name for row in rows]


# --------------------------------------------------------------------------
# Not found
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "error, detail, calls",
    [
        (
            FermentableNotFound,
            "Fermentable not found",
            (
                lambda db: svc.get_fermentable(db, 999999),
                lambda db: svc.update_fermentable(
                    db, 999999, LibraryFermentableUpdate(name="x")),
                lambda db: svc.delete_fermentable(db, 999999),
            ),
        ),
        (
            HopNotFound,
            "Hop not found",
            (
                lambda db: svc.get_hop(db, 999999),
                lambda db: svc.update_hop(db, 999999, LibraryHopUpdate(name="x")),
                lambda db: svc.delete_hop(db, 999999, hard_delete=True),
            ),
        ),
        (
            YeastNotFound,
            "Yeast not found",
            (
                lambda db: svc.get_yeast(db, 999999),
                lambda db: svc.update_yeast(db, 999999, LibraryYeastUpdate(name="x")),
                lambda db: svc.delete_yeast(db, 999999),
            ),
        ),
        (
            MiscNotFound,
            "Misc ingredient not found",
            (
                lambda db: svc.get_misc(db, 999999),
                lambda db: svc.update_misc(db, 999999, LibraryMiscUpdate(name="x")),
                lambda db: svc.delete_misc(db, 999999),
            ),
        ),
    ],
)
def test_not_found_errors_carry_the_old_detail(db_session, error, detail, calls):
    for call in calls:
        with pytest.raises(error) as exc:
            call(db_session)
        assert exc.value.detail == detail
        assert isinstance(exc.value, IngredientLibraryError)


# --------------------------------------------------------------------------
# Fermentables
# --------------------------------------------------------------------------


def test_create_fermentable_fills_srm_from_ebc_unless_srm_was_sent(db_session):
    derived = _fermentable(db_session, "Pilsner", color_ebc_min=3.0, color_ebc_max=4.2)
    assert derived.color_srm_min == pytest.approx(ebc_to_srm(3.0))
    assert derived.color_srm_max == pytest.approx(ebc_to_srm(4.2))

    sent = _fermentable(
        db_session, "Munich", color_ebc_min=20, color_srm_min=9.5, color_ebc_max=25
    )
    assert sent.color_srm_min == pytest.approx(9.5)
    assert sent.color_srm_max == pytest.approx(ebc_to_srm(25))

    no_colour = _fermentable(db_session, "Sugar")
    assert no_colour.color_srm_min is None and no_colour.color_srm_max is None


@pytest.mark.parametrize("bound", ["min", "max"])
def test_create_fermentable_derives_srm_0_from_ebc_0(db_session, bound):
    """#618: the derivation tested the EBC for truth, so EBC 0 stored SRM NULL."""
    item = _fermentable(db_session, "Dextrose", **{f"color_ebc_{bound}": 0})

    assert getattr(item, f"color_ebc_{bound}") == 0
    assert getattr(item, f"color_srm_{bound}") == 0


def test_create_fermentable_keeps_an_srm_0_that_was_sent(db_session):
    """An SRM sent is kept as sent -- 0 too, which was not truthy either."""
    item = _fermentable(db_session, "Rice Hulls", color_ebc_min=2, color_srm_min=0)

    assert item.color_srm_min == 0


def test_update_fermentable_recomputes_srm_only_for_the_ebc_that_was_sent(db_session):
    item = _fermentable(db_session, "Vienna", color_ebc_min=6, color_ebc_max=10)
    srm_max_before = item.color_srm_max

    updated = svc.update_fermentable(
        db_session, item.id, LibraryFermentableUpdate(color_ebc_min=8)
    )
    assert updated.color_srm_min == pytest.approx(ebc_to_srm(8))
    assert updated.color_srm_max == pytest.approx(srm_max_before)

    # An SRM sent with its EBC is kept as sent.
    updated = svc.update_fermentable(
        db_session,
        item.id,
        LibraryFermentableUpdate(color_ebc_max=12, color_srm_max=7),
    )
    assert updated.color_srm_max == pytest.approx(7)


def test_update_fermentable_writes_only_what_was_sent(db_session):
    item = _fermentable(
        db_session, "Maris Otter", origin="UK", manufacturer="Crisp", type="grain"
    )

    updated = svc.update_fermentable(
        db_session, item.id, LibraryFermentableUpdate(origin="England")
    )

    assert (updated.name, updated.origin, updated.manufacturer, updated.type) == (
        "Maris Otter", "England", "Crisp", "grain",
    )


def test_list_fermentables_filters(db_session):
    _fermentable(
        db_session, "Pilsner Malt", name_local="Plzensky slad", type="grain",
        category="base malt", origin="Czech Republic", manufacturer="Viking Malt",
        color_ebc_min=3, color_ebc_max=4, aliases=["Pils", "Bohemian"],
    )
    _fermentable(
        db_session, "Chocolate Malt", type="grain", category="roasted",
        origin="Belgium", manufacturer="Castle", color_ebc_min=800, color_ebc_max=1000,
    )
    _fermentable(db_session, "Candi Sugar", type="sugar", origin="Belgium")
    retired = _fermentable(db_session, "Retired Malt", type="grain")
    svc.delete_fermentable(db_session, retired.id)

    def names(**filters):
        return _names(svc.list_fermentables(db_session, **filters))

    assert names() == ["Candi Sugar", "Chocolate Malt", "Pilsner Malt"]
    assert "Retired Malt" in names(active_only=False)
    # search: name, name_local, manufacturer and the aliases
    assert names(search="pilsner") == ["Pilsner Malt"]
    assert names(search="slad") == ["Pilsner Malt"]
    assert names(search="viking") == ["Pilsner Malt"]
    assert names(search="bohemian") == ["Pilsner Malt"]
    assert names(type="sugar") == ["Candi Sugar"]
    assert names(category="roasted") == ["Chocolate Malt"]
    assert names(origin="belg") == ["Candi Sugar", "Chocolate Malt"]
    assert names(manufacturer="cast") == ["Chocolate Malt"]
    assert names(min_color_ebc=100) == ["Chocolate Malt"]
    assert names(max_color_ebc=10) == ["Pilsner Malt"]
    # by name, then offset and limit
    assert names(limit=1) == ["Candi Sugar"]
    assert names(offset=1, limit=1) == ["Chocolate Malt"]


def test_list_fermentables_by_supplier(db_session):
    from Database.Models.Ingredients.ingredient_library import Supplier

    supplier = Supplier(name="Svc MaltCo")
    db_session.add(supplier)
    db_session.commit()
    _fermentable(db_session, "Theirs", supplier_id=supplier.id)
    _fermentable(db_session, "Nobody's")

    assert _names(svc.list_fermentables(db_session, supplier_id=supplier.id)) == [
        "Theirs"
    ]


def test_delete_fermentable_is_soft_unless_hard(db_session):
    soft = _fermentable(db_session, "Soft")
    hard = _fermentable(db_session, "Hard")

    svc.delete_fermentable(db_session, soft.id)
    svc.delete_fermentable(db_session, hard.id, hard_delete=True)

    assert svc.get_fermentable(db_session, soft.id).is_active is False
    with pytest.raises(FermentableNotFound):
        svc.get_fermentable(db_session, hard.id)
    assert db_session.query(LibraryFermentable).count() == 1


# --------------------------------------------------------------------------
# Hops, yeasts, miscs
# --------------------------------------------------------------------------


def test_list_hops_filters(db_session):
    _hop(
        db_session, "Saaz", name_local="Zatecky", type="aroma", form="pellet",
        origin="Czech Republic", alpha_acid_min=2.5, alpha_acid_max=4.5,
        aliases=["Saazer"],
    )
    _hop(
        db_session, "Magnum", type="bittering", form="leaf", origin="Germany",
        alpha_acid_min=11, alpha_acid_max=16,
    )
    gone = _hop(db_session, "Gone Hop", type="aroma")
    svc.delete_hop(db_session, gone.id)

    def names(**filters):
        return _names(svc.list_hops(db_session, **filters))

    assert names() == ["Magnum", "Saaz"]
    assert names(active_only=False) == ["Gone Hop", "Magnum", "Saaz"]
    assert names(search="zatec") == ["Saaz"]
    assert names(search="saazer") == ["Saaz"]
    assert names(type="bittering") == ["Magnum"]
    assert names(form="pellet") == ["Saaz"]
    assert names(origin="german") == ["Magnum"]
    assert names(min_alpha=10) == ["Magnum"]
    assert names(max_alpha=5) == ["Saaz"]
    assert names(offset=1) == ["Saaz"]


def test_list_yeasts_filters(db_session):
    _yeast(
        db_session, "SafAle US-05", product_id="US-05", type="ale", form="dry",
        laboratory="Fermentis", flocculation="medium", aliases=["Chico"],
    )
    _yeast(
        db_session, "Bohemian Lager", product_id="WLP802", type="lager",
        form="liquid", laboratory="White Labs", flocculation="high",
    )

    def names(**filters):
        return _names(svc.list_yeasts(db_session, **filters))

    assert names() == ["Bohemian Lager", "SafAle US-05"]
    # search: name, product id, laboratory and the aliases
    assert names(search="wlp") == ["Bohemian Lager"]
    assert names(search="fermentis") == ["SafAle US-05"]
    assert names(search="chico") == ["SafAle US-05"]
    assert names(type="lager") == ["Bohemian Lager"]
    assert names(form="dry") == ["SafAle US-05"]
    assert names(laboratory="white") == ["Bohemian Lager"]
    assert names(flocculation="medium") == ["SafAle US-05"]
    assert names(limit=1) == ["Bohemian Lager"]


def test_list_miscs_filters(db_session):
    _misc(db_session, "Irish Moss", type="fining", use="boil", aliases=["Carrageenan"])
    _misc(db_session, "Coriander", name_local="Koriander", type="spice", use="boil")
    _misc(db_session, "Gypsum", type="water agent", use="mash")

    def names(**filters):
        return _names(svc.list_miscs(db_session, **filters))

    assert names() == ["Coriander", "Gypsum", "Irish Moss"]
    assert names(search="koriander") == ["Coriander"]
    assert names(search="carrageenan") == ["Irish Moss"]
    assert names(type="spice") == ["Coriander"]
    assert names(use="mash") == ["Gypsum"]
    assert names(use="boil", offset=1) == ["Irish Moss"]


@pytest.mark.parametrize(
    "make, update, schema, get, delete, model, error",
    [
        (_hop, svc.update_hop, LibraryHopUpdate, svc.get_hop, svc.delete_hop,
         LibraryHop, HopNotFound),
        (_yeast, svc.update_yeast, LibraryYeastUpdate, svc.get_yeast,
         svc.delete_yeast, LibraryYeast, YeastNotFound),
        (_misc, svc.update_misc, LibraryMiscUpdate, svc.get_misc, svc.delete_misc,
         LibraryMisc, MiscNotFound),
    ],
)
def test_update_and_delete_for_the_other_three_types(
    db_session, make, update, schema, get, delete, model, error
):
    kept = make(db_session, "Kept", type="first")
    dropped = make(db_session, "Dropped")

    updated = update(db_session, kept.id, schema(name="Renamed"))
    assert (updated.name, updated.type) == ("Renamed", "first")

    delete(db_session, kept.id)
    assert get(db_session, kept.id).is_active is False

    delete(db_session, dropped.id, hard_delete=True)
    with pytest.raises(error):
        get(db_session, dropped.id)
    assert db_session.query(model).count() == 1


# --------------------------------------------------------------------------
# Price history
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "ingredient_type, make",
    [("fermentable", _fermentable), ("hop", _hop), ("yeast", _yeast), ("misc", _misc)],
)
def test_record_price_writes_through_to_the_ingredient(db_session, ingredient_type, make):
    item = make(db_session, f"Priced {ingredient_type}")

    row = svc.record_price(
        db_session,
        PriceHistoryCreate(
            ingredient_type=ingredient_type,
            ingredient_id=item.id,
            price=Decimal("4.50"),
            currency="DKK",
            unit="per kg",
        ),
    )

    assert row.id is not None
    db_session.refresh(item)
    assert item.current_price == Decimal("4.50")
    assert item.price_currency == "DKK"
    assert item.price_per_unit == "per kg"


def test_record_price_without_a_unit_keeps_the_ingredients_unit(db_session):
    item = _hop(db_session, "Unit Hop", price_per_unit="per 100g")

    svc.record_price(
        db_session,
        PriceHistoryCreate(ingredient_type="hop", ingredient_id=item.id, price=3),
    )

    db_session.refresh(item)
    assert item.current_price == Decimal("3")
    assert item.price_currency == "EUR"
    assert item.price_per_unit == "per 100g"


def test_record_price_for_a_missing_ingredient_still_keeps_the_row(db_session):
    row = svc.record_price(
        db_session,
        PriceHistoryCreate(ingredient_type="yeast", ingredient_id=999999, price=7),
    )

    assert db_session.query(PriceHistory).filter(PriceHistory.id == row.id).count() == 1


def test_list_price_history_filters_newest_first_and_limits(db_session):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    rows = [
        ("hop", 1, 10),
        ("hop", 1, 11),
        ("hop", 2, 12),
        ("misc", 1, 13),
    ]
    for day, (ingredient_type, ingredient_id, price) in enumerate(rows):
        db_session.add(
            PriceHistory(
                ingredient_type=ingredient_type,
                ingredient_id=ingredient_id,
                price=price,
                recorded_at=start + timedelta(days=day),
            )
        )
    db_session.commit()

    def prices(**filters):
        return [int(r.price) for r in svc.list_price_history(db_session, **filters)]

    assert prices() == [13, 12, 11, 10]
    assert prices(ingredient_type="hop") == [12, 11, 10]
    assert prices(ingredient_type="hop", ingredient_id=1) == [11, 10]
    assert prices(limit=2) == [13, 12]


# --------------------------------------------------------------------------
# Search across all four types
# --------------------------------------------------------------------------


def test_search_all_groups_by_type_and_skips_inactive(db_session):
    _fermentable(db_session, "Cara Gold", type="grain", manufacturer="Castle")
    _fermentable(db_session, "Pale Ale Malt", manufacturer="Goldmalt")
    retired = _fermentable(db_session, "Old Gold")
    svc.delete_fermentable(db_session, retired.id)
    _hop(db_session, "Golding", type="aroma", origin="UK")
    _yeast(db_session, "Golden Ale Yeast", product_id="G-1", laboratory="Lab")
    _yeast(db_session, "Kveik", product_id="K-9", laboratory="Gold Labs")
    _misc(db_session, "Gold Flakes", type="other")

    found = svc.search_all(db_session, "gold")

    assert sorted(f["name"] for f in found["fermentables"]) == [
        "Cara Gold", "Pale Ale Malt",
    ]
    cara = next(f for f in found["fermentables"] if f["name"] == "Cara Gold")
    assert set(cara) == {"id", "name", "type", "manufacturer"}
    assert (cara["type"], cara["manufacturer"]) == ("grain", "Castle")
    assert [(h["name"], h["type"], h["origin"]) for h in found["hops"]] == [
        ("Golding", "aroma", "UK")
    ]
    assert sorted((y["name"], y["product_id"], y["laboratory"]) for y in found["yeasts"]) == [
        ("Golden Ale Yeast", "G-1", "Lab"), ("Kveik", "K-9", "Gold Labs"),
    ]
    assert [(m["name"], m["type"]) for m in found["miscs"]] == [("Gold Flakes", "other")]


def test_search_all_limits_to_the_types_asked_for(db_session):
    _fermentable(db_session, "Amber One")
    _fermentable(db_session, "Amber Two")
    _hop(db_session, "Amber Hop")
    _misc(db_session, "Amber Misc")

    found = svc.search_all(db_session, "amber", types="hop,misc")
    assert found["fermentables"] == [] and found["yeasts"] == []
    assert _names_of(found["hops"]) == ["Amber Hop"]
    assert _names_of(found["miscs"]) == ["Amber Misc"]

    # ``limit`` is per type.
    limited = svc.search_all(db_session, "amber", limit=1)
    assert len(limited["fermentables"]) == 1 and len(limited["hops"]) == 1


def _names_of(results):
    return [r["name"] for r in results]


# --------------------------------------------------------------------------
# #611
# --------------------------------------------------------------------------


@pytest.mark.parametrize("bad_type", ["grain", "Hop", ""])
def test_record_price_refuses_an_unknown_type_before_writing(db_session, bad_type):
    # model_construct: the schema refuses it too; this is the service's own guard.
    price = PriceHistoryCreate.model_construct(
        ingredient_type=bad_type, ingredient_id=1, price=3, currency="EUR", unit=None
    )

    with pytest.raises(UnknownIngredientType) as exc:
        svc.record_price(db_session, price)

    assert "fermentable, hop, yeast or misc" in exc.value.detail
    assert isinstance(exc.value, IngredientLibraryError)
    assert db_session.query(PriceHistory).count() == 0


def test_record_price_writes_the_row_and_the_current_price_in_one_commit(
    db_session, monkeypatch
):
    item = _hop(db_session, "Committed Hop")
    commits = []
    real_commit = db_session.commit

    def commit():
        commits.append(True)
        real_commit()

    monkeypatch.setattr(db_session, "commit", commit)
    row = svc.record_price(
        db_session,
        PriceHistoryCreate(ingredient_type="hop", ingredient_id=item.id, price=9),
    )

    assert len(commits) == 1
    assert row.id is not None and row.recorded_at is not None
    db_session.refresh(item)
    assert item.current_price == Decimal("9")


@pytest.mark.parametrize("bound", ["min", "max"])
def test_update_fermentable_clears_a_colour_bound(db_session, bound):
    item = _fermentable(db_session, "Clearable", color_ebc_min=6, color_ebc_max=10)

    updated = svc.update_fermentable(
        db_session, item.id, LibraryFermentableUpdate(**{f"color_ebc_{bound}": None})
    )

    assert getattr(updated, f"color_ebc_{bound}") is None
    assert getattr(updated, f"color_srm_{bound}") is None
    other = "max" if bound == "min" else "min"
    assert getattr(updated, f"color_ebc_{other}") is not None
    assert getattr(updated, f"color_srm_{other}") is not None


def test_list_fermentables_runs_no_count(db_session):
    _fermentable(db_session, "Counted")
    statements = []

    def capture(conn, cursor, statement, *args):
        statements.append(statement.lower())

    engine = db_session.get_bind()
    event.listen(engine, "before_cursor_execute", capture)
    try:
        assert _names(svc.list_fermentables(db_session)) == ["Counted"]
    finally:
        event.remove(engine, "before_cursor_execute", capture)

    assert len(statements) == 1
    assert "count(" not in statements[0]


def test_search_all_strips_spaces_around_types(db_session):
    _fermentable(db_session, "Spaced Malt")
    _hop(db_session, "Spaced Hop")
    _misc(db_session, "Spaced Misc")

    found = svc.search_all(db_session, "spaced", types=" hop , fermentable ")

    assert _names_of(found["hops"]) == ["Spaced Hop"]
    assert _names_of(found["fermentables"]) == ["Spaced Malt"]
    assert found["miscs"] == []
