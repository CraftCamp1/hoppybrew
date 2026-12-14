"""The yeast management service, called directly: no ``TestClient`` (#313).

``test_yeast_management.py`` and ``test_yeast_harvest_graph.py`` prove the
routes still answer the same; these pin the service functions themselves: the
refusals, the filters, the generation that follows the parent, the
genealogy, and when an inventory yeast's viability is stored.
"""

from datetime import datetime, timedelta, timezone

import pytest

import Database.Models as models
import Database.Schemas as schemas
from modules import yeast_management_service as svc
from modules.yeast_management_service import (
    InventoryYeastNotFound,
    ParentHarvestNotFound,
    ParentHarvestOtherStrain,
    YeastHarvestNotFound,
    YeastManagementError,
    YeastStrainNotFound,
)


def _strain(db, name="WLP001", **fields):
    return svc.create_strain(db, schemas.YeastStrainCreate(name=name, **fields))


def _harvest(db, strain_id, **fields):
    data = {"yeast_strain_id": strain_id, "quantity_harvested": 200, "unit": "ml"}
    data.update(fields)
    harvest = schemas.YeastHarvestCreate(**data)
    svc.check_new_harvest(db, harvest)
    return svc.create_harvest(db, harvest)


def test_not_found_errors_carry_the_old_detail(db_session):
    for call in (
        lambda: svc.get_strain(db_session, 999),
        lambda: svc.update_strain(db_session, 999, schemas.YeastStrainUpdate(notes="x")),
        lambda: svc.delete_strain(db_session, 999),
        lambda: svc.check_new_harvest(db_session, schemas.YeastHarvestCreate(
            yeast_strain_id=999, quantity_harvested=1, unit="ml")),
    ):
        with pytest.raises(YeastStrainNotFound) as exc:
            call()
        assert exc.value.detail == "Yeast strain not found"
        assert isinstance(exc.value, YeastManagementError)

    for call in (
        lambda: svc.get_harvest(db_session, 999),
        lambda: svc.update_harvest(db_session, 999, schemas.YeastHarvestUpdate(notes="x")),
        lambda: svc.delete_harvest(db_session, 999),
        lambda: svc.harvest_genealogy(db_session, 999),
    ):
        with pytest.raises(YeastHarvestNotFound) as exc:
            call()
        assert exc.value.detail == "Yeast harvest not found"

    strain = _strain(db_session)
    with pytest.raises(ParentHarvestNotFound) as exc:
        svc.check_new_harvest(db_session, schemas.YeastHarvestCreate(
            yeast_strain_id=strain.id, quantity_harvested=1, unit="ml",
            parent_harvest_id=999))
    assert exc.value.detail == "Parent harvest not found"

    with pytest.raises(InventoryYeastNotFound) as exc:
        svc.inventory_yeast_viability(db_session, 999)
    assert exc.value.detail == "Inventory yeast not found"


def test_list_strains_filters_by_lab_and_type_case_insensitively(db_session):
    _strain(db_session, "WLP001", laboratory="White Labs", type="Ale")
    _strain(db_session, "US-05", laboratory="Fermentis", type="Ale")
    _strain(db_session, "W34/70", laboratory="Fermentis", type="Lager")

    assert [s.name for s in svc.list_strains(db_session)] == ["WLP001", "US-05", "W34/70"]
    assert [s.name for s in svc.list_strains(db_session, laboratory="ferm")] == [
        "US-05", "W34/70"]
    assert [s.name for s in svc.list_strains(db_session, yeast_type="LAG")] == ["W34/70"]
    assert [s.name for s in svc.list_strains(db_session, skip=1, limit=1)] == ["US-05"]


def test_strain_update_is_partial_and_delete_removes_it(db_session):
    strain = _strain(db_session, laboratory="White Labs")

    strain = svc.update_strain(db_session, strain.id, schemas.YeastStrainUpdate(notes="clean"))
    assert (strain.notes, strain.laboratory) == ("clean", "White Labs")

    svc.delete_strain(db_session, strain.id)
    assert db_session.query(models.YeastStrain).count() == 0


def test_a_harvest_without_a_date_is_dated_now(db_session):
    strain = _strain(db_session)
    before = datetime.now(timezone.utc) - timedelta(seconds=5)

    harvest = _harvest(db_session, strain.id)

    assert harvest.harvest_date >= before
    dated = _harvest(db_session, strain.id, harvest_date=datetime(2026, 1, 1, tzinfo=timezone.utc))
    assert dated.harvest_date == datetime(2026, 1, 1, tzinfo=timezone.utc)


def test_a_child_harvest_is_at_least_one_generation_past_its_parent(db_session):
    strain = _strain(db_session)
    parent = _harvest(db_session, strain.id, generation=3)

    assert _harvest(db_session, strain.id, parent_harvest_id=parent.id).generation == 4
    assert _harvest(
        db_session, strain.id, parent_harvest_id=parent.id, generation=3).generation == 4
    # A generation already past the parent's is kept.
    assert _harvest(
        db_session, strain.id, parent_harvest_id=parent.id, generation=9).generation == 9


def test_a_refused_harvest_writes_nothing(db_session):
    strain = _strain(db_session)
    with pytest.raises(ParentHarvestNotFound):
        _harvest(db_session, strain.id, parent_harvest_id=999)
    assert db_session.query(models.YeastHarvest).count() == 0


def test_a_parent_harvest_of_another_strain_is_refused(db_session):
    a = _strain(db_session, "A")
    b = _strain(db_session, "B")
    parent = _harvest(db_session, a.id)

    with pytest.raises(ParentHarvestOtherStrain) as exc:
        _harvest(db_session, b.id, parent_harvest_id=parent.id)
    assert exc.value.detail == "The parent harvest is of another yeast strain"
    assert isinstance(exc.value, YeastManagementError)
    assert db_session.query(models.YeastHarvest).count() == 1


def test_list_harvests_newest_first_with_filters(db_session):
    a = _strain(db_session, "A")
    b = _strain(db_session, "B")
    day = lambda d: datetime(2026, 1, d, tzinfo=timezone.utc)  # noqa: E731
    _harvest(db_session, a.id, harvest_date=day(1), status="active")
    _harvest(db_session, b.id, harvest_date=day(3), status="used")
    _harvest(db_session, a.id, harvest_date=day(2), status="used")

    def dates(harvests):
        return [h.harvest_date.day for h in harvests]

    assert dates(svc.list_harvests(db_session)) == [3, 2, 1]
    assert dates(svc.list_harvests(db_session, yeast_strain_id=a.id)) == [2, 1]
    assert dates(svc.list_harvests(db_session, status="used")) == [3, 2]
    assert dates(svc.list_harvests(db_session, skip=1, limit=1)) == [2]


def test_harvest_update_is_partial_and_delete_removes_it(db_session):
    strain = _strain(db_session)
    harvest = _harvest(db_session, strain.id, notes="keep")

    harvest = svc.update_harvest(
        db_session, harvest.id, schemas.YeastHarvestUpdate(status="depleted"))
    assert (harvest.status, harvest.notes) == ("depleted", "keep")

    svc.delete_harvest(db_session, harvest.id)
    assert db_session.query(models.YeastHarvest).count() == 0


def test_genealogy_walks_up_to_the_root_and_down_the_tree(db_session):
    strain = _strain(db_session)
    root = _harvest(db_session, strain.id)
    child = _harvest(db_session, strain.id, parent_harvest_id=root.id)
    grandchild = _harvest(db_session, strain.id, parent_harvest_id=child.id)
    sibling = _harvest(db_session, strain.id, parent_harvest_id=root.id)

    tree = svc.harvest_genealogy(db_session, root.id)
    assert tree["current"] is root
    assert tree["ancestors"] == []
    assert tree["descendants"] == [
        {"harvest": child, "children": [{"harvest": grandchild, "children": []}]},
        {"harvest": sibling, "children": []},
    ]

    tree = svc.harvest_genealogy(db_session, grandchild.id)
    assert tree["ancestors"] == [child, root]
    assert tree["descendants"] == []


def _inventory_yeast(db, **fields):
    yeast = models.InventoryYeast(name="Inv", **fields)
    db.add(yeast)
    db.commit()
    return yeast


def test_inventory_viability_is_computed_and_never_stored(db_session, monkeypatch):
    """#672: the GET behind this is read-only. Storing the answer also fed the
    decayed figure back in as the next read's starting point, so every read
    took the age loss again (90 -> 81 -> 72 ...)."""
    made = datetime.now(timezone.utc) - timedelta(days=40)
    yeast = _inventory_yeast(
        db_session, form="Dry", generation=2, manufacture_date=made, current_viability=90.0)
    commits = []
    monkeypatch.setattr(db_session, "commit", lambda: commits.append(True))

    first = svc.inventory_yeast_viability(db_session, yeast.id)
    second = svc.inventory_yeast_viability(db_session, yeast.id)

    assert first == second
    assert first["current_viability"] < 90.0
    assert commits == []
    assert not db_session.dirty
    db_session.refresh(yeast)
    assert yeast.current_viability == 90.0
    assert yeast.last_viability_check is None


def test_inventory_viability_defaults_to_liquid_full_strength_first_generation(
    db_session, monkeypatch
):
    yeast = _inventory_yeast(db_session)
    seen = {}

    def calculate(**kwargs):
        seen.update(kwargs)
        return {"current_viability": 100.0}

    monkeypatch.setattr(svc.YeastViabilityCalculator, "calculate_viability", calculate)

    svc.inventory_yeast_viability(db_session, yeast.id)

    assert seen == {
        "yeast_form": "Liquid",
        "manufacture_date": None,
        "expiry_date": None,
        "initial_viability": 100.0,
        "generation": 0,
    }
