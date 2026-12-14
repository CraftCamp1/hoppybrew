"""The ingredient substitute service, called directly: no ``TestClient`` (#313).

``test_ingredient_substitutes.py`` proves the ``/substitutes`` routes still
answer the same; these pin the service functions themselves: the refusals,
the summaries, the filters and the search, the manufacturer list, and the
bulk import that reuses groups and skips entries it already has.
"""

import pytest

from Database.Models.Ingredients.ingredient_substitutes import (
    IngredientSubstituteEntry,
    IngredientSubstituteGroup,
)
from Database.Schemas.ingredient_substitutes import (
    BulkSubstituteImport,
    IngredientTypeEnum,
    SubstituteEntryCreate,
    SubstituteEntryUpdate,
    SubstituteGroupCreate,
    SubstituteGroupUpdate,
)
from modules import ingredient_substitute_service as svc
from modules.ingredient_substitute_service import (
    SubstituteEntryNotFound,
    SubstituteError,
    SubstituteGroupExists,
    SubstituteGroupNotFound,
)

FERMENTABLE = IngredientTypeEnum.FERMENTABLE
HOP = IngredientTypeEnum.HOP


def _group(db, name="Pilsner malt", entries=None, **fields):
    return svc.create_group(db, SubstituteGroupCreate(
        name=name,
        entries=[SubstituteEntryCreate(**e) for e in entries] if entries else None,
        **fields,
    ))


def test_not_found_errors_carry_the_old_detail(db_session):
    group_calls = (
        lambda: svc.get_group(db_session, 999),
        lambda: svc.update_group(db_session, 999, SubstituteGroupUpdate(notes="x")),
        lambda: svc.delete_group(db_session, 999),
        lambda: svc.list_entries(db_session, 999),
        lambda: svc.add_entry(db_session, 999, SubstituteEntryCreate(name="x")),
    )
    for call in group_calls:
        with pytest.raises(SubstituteGroupNotFound) as exc:
            call()
        assert exc.value.detail == "Substitute group not found"
        assert isinstance(exc.value, SubstituteError)

    for call in (
        lambda: svc.get_entry(db_session, 999),
        lambda: svc.update_entry(db_session, 999, SubstituteEntryUpdate(notes="x")),
        lambda: svc.delete_entry(db_session, 999),
    ):
        with pytest.raises(SubstituteEntryNotFound) as exc:
            call()
        assert exc.value.detail == "Entry not found"

    # An entry for a missing group was refused before it was written.
    assert db_session.query(IngredientSubstituteEntry).count() == 0


def test_create_group_writes_its_entries(db_session):
    group = _group(db_session, entries=[
        {"name": "Pils", "manufacturer": "Weyermann", "ebc_value": "3"},
        {"name": "Pils CZ", "manufacturer": "Bestmalz", "group_id": 999},
    ], ebc_min=2, ebc_max=4)

    assert group.ingredient_type == "fermentable"
    assert {e.name for e in group.entries} == {"Pils", "Pils CZ"}
    # Every entry belongs to the new group, whatever the body said.
    assert {e.group_id for e in group.entries} == {group.id}


def test_summary_counts_entries_and_sorts_distinct_manufacturers(db_session):
    group = _group(db_session, entries=[
        {"name": "a", "manufacturer": "Weyermann"},
        {"name": "b", "manufacturer": "Bestmalz"},
        {"name": "c", "manufacturer": "Weyermann"},
        {"name": "d"},
    ])

    summary = svc.group_summary(group)

    assert summary.entry_count == 4
    assert summary.manufacturer_list == ["Bestmalz", "Weyermann"]
    assert summary.name == "Pilsner malt"


def test_list_groups_active_only_by_name_with_filters(db_session):
    _group(db_session, "Vienna")
    _group(db_session, "Cascade", ingredient_type=HOP)
    _group(db_session, "Munich")
    _group(db_session, "Old", is_active=False)

    assert [g.name for g in svc.list_groups(db_session)] == [
        "Cascade", "Munich", "Vienna"]
    assert [g.name for g in svc.list_groups(db_session, HOP)] == ["Cascade"]
    assert [g.name for g in svc.list_groups(db_session, search="UNI")] == ["Munich"]
    assert [g.name for g in svc.list_groups(db_session, skip=1, limit=1)] == ["Munich"]


def test_update_group_stores_the_type_value_and_only_sent_fields(db_session):
    group = _group(db_session, description="keep")

    updated = svc.update_group(
        db_session, group.id, SubstituteGroupUpdate(ingredient_type=HOP)
    )

    assert updated.ingredient_type == "hop"
    assert updated.description == "keep"


def test_delete_group_takes_its_entries(db_session):
    group = _group(db_session, entries=[{"name": "a"}, {"name": "b"}])
    other = _group(db_session, "Other", entries=[{"name": "c"}])

    svc.delete_group(db_session, group.id)

    assert db_session.query(IngredientSubstituteGroup).count() == 1
    assert [e.group_id for e in db_session.query(IngredientSubstituteEntry)] == [other.id]


def test_entries_add_update_delete(db_session):
    group = _group(db_session)
    other = _group(db_session, "Other")

    entry = svc.add_entry(db_session, group.id, SubstituteEntryCreate(
        name="Pils DK", manufacturer="Viking", group_id=other.id))
    assert entry.group_id == group.id
    assert svc.list_entries(db_session, group.id) == [entry]

    entry = svc.update_entry(
        db_session, entry.id, SubstituteEntryUpdate(is_verified=True))
    assert entry.is_verified is True and entry.manufacturer == "Viking"

    svc.delete_entry(db_session, entry.id)
    assert svc.list_entries(db_session, group.id) == []


def test_search_matches_group_names_entry_names_and_manufacturers(db_session):
    _group(db_session, "Pilsner malt", entries=[{"name": "Pils", "manufacturer": "Weyermann"}])
    _group(db_session, "Vienna", entries=[{"name": "Wien", "manufacturer": "Viking"}])
    _group(db_session, "Cascade", ingredient_type=HOP,
           entries=[{"name": "Cascade US", "manufacturer": "Yakima"}])
    _group(db_session, "Pils old", is_active=False)

    assert [g.name for g in svc.search_groups(db_session, "pils")] == ["Pilsner malt"]
    assert [g.name for g in svc.search_groups(db_session, "VIKING")] == ["Vienna"]
    assert [g.name for g in svc.search_groups(db_session, "i")] == [
        "Cascade", "Pilsner malt", "Vienna"]
    assert [g.name for g in svc.search_groups(db_session, "i", HOP)] == ["Cascade"]
    assert svc.search_groups(db_session, "viking", HOP) == []


def test_a_second_group_with_the_same_name_and_type_is_refused(db_session):
    _group(db_session, "Pilsner malt")

    with pytest.raises(SubstituteGroupExists) as exc:
        _group(db_session, "Pilsner malt", entries=[{"name": "W"}])
    assert exc.value.detail == (
        "A fermentable substitute group named 'Pilsner malt' already exists")
    assert isinstance(exc.value, SubstituteError)
    assert db_session.query(IngredientSubstituteGroup).count() == 1
    assert db_session.query(IngredientSubstituteEntry).count() == 0

    # Another type is another group.
    _group(db_session, "Pilsner malt", ingredient_type=HOP)
    assert db_session.query(IngredientSubstituteGroup).count() == 2


def test_an_update_onto_a_taken_name_and_type_is_refused(db_session):
    _group(db_session, "Pilsner malt")
    _group(db_session, "Cascade", ingredient_type=HOP)
    vienna = _group(db_session, "Vienna")

    for update in (
        SubstituteGroupUpdate(name="Pilsner malt"),
        SubstituteGroupUpdate(name="Cascade", ingredient_type=HOP),
    ):
        with pytest.raises(SubstituteGroupExists):
            svc.update_group(db_session, vienna.id, update)
        db_session.expire_all()
        kept = svc.get_group(db_session, vienna.id)
        assert (kept.name, kept.ingredient_type) == ("Vienna", "fermentable")

    # Its own name and type, or a name free in the new type, are fine.
    assert svc.update_group(
        db_session, vienna.id, SubstituteGroupUpdate(name="Vienna", notes="x")
    ).notes == "x"
    assert svc.update_group(
        db_session, vienna.id, SubstituteGroupUpdate(ingredient_type=HOP)
    ).ingredient_type == "hop"
    assert svc.update_group(
        db_session, vienna.id, SubstituteGroupUpdate(name="Pilsner malt")
    ).name == "Pilsner malt"


def test_list_manufacturers_leaves_out_inactive_groups(db_session):
    _group(db_session, entries=[{"name": "a", "manufacturer": "Weyermann"}])
    _group(db_session, "Retired", is_active=False, entries=[
        {"name": "b", "manufacturer": "Gone Maltings"},
        {"name": "c", "manufacturer": "Weyermann"},
    ])

    assert svc.list_manufacturers(db_session) == ["Weyermann"]
    assert svc.list_manufacturers(db_session, FERMENTABLE) == ["Weyermann"]


def test_list_manufacturers_distinct_sorted_and_by_type(db_session):
    _group(db_session, entries=[
        {"name": "a", "manufacturer": "Weyermann"},
        {"name": "b", "manufacturer": "Bestmalz"},
        {"name": "c", "manufacturer": "Weyermann"},
        {"name": "d"},
    ])
    _group(db_session, "Cascade", ingredient_type=HOP,
           entries=[{"name": "e", "manufacturer": "Yakima"}])

    assert svc.list_manufacturers(db_session) == ["Bestmalz", "Weyermann", "Yakima"]
    assert svc.list_manufacturers(db_session, HOP) == ["Yakima"]
    assert svc.list_manufacturers(db_session, FERMENTABLE) == ["Bestmalz", "Weyermann"]


def test_bulk_import_reuses_groups_and_skips_known_manufacturers(db_session):
    _group(db_session, "Pilsner malt", entries=[{"name": "W", "manufacturer": "Weyermann"}])
    data = BulkSubstituteImport(groups=[
        SubstituteGroupCreate(name="Pilsner malt", entries=[
            SubstituteEntryCreate(name="W2", manufacturer="Weyermann"),
            SubstituteEntryCreate(name="C", manufacturer="Castle"),
        ]),
        # Same name, other type: a group of its own.
        SubstituteGroupCreate(name="Pilsner malt", ingredient_type=HOP, entries=[
            SubstituteEntryCreate(name="x", manufacturer="Y"),
        ]),
        SubstituteGroupCreate(name="Munich"),
    ])

    assert svc.bulk_import(db_session, data) == (2, 2)
    assert svc.bulk_import(db_session, data) == (0, 0)

    pils = db_session.query(IngredientSubstituteGroup).filter_by(
        name="Pilsner malt", ingredient_type="fermentable").one()
    assert sorted(e.name for e in pils.entries) == ["C", "W"]
    assert db_session.query(IngredientSubstituteGroup).count() == 3
