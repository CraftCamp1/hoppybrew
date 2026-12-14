"""The harvest generation graph, and the SAWarning it used to raise (#219 T3).

``YeastHarvest`` is a self-referential adjacency list: ``parent_harvest`` and
``child_harvests`` are the two ends of one foreign key. They were declared
independently, so SQLAlchemy saw two relationships writing
``yeast_harvests.parent_harvest_id`` and warned about the conflict on every
single startup - one of the two lines standing between this app and a clean
boot log. ``back_populates`` says they are one relationship, which is both the
fix and the truth. Mapper configuration only: no DDL, ``alembic check`` stays
clean.
"""

from sqlalchemy import inspect as sa_inspect

from Database.Models.yeast_management import YeastHarvest, YeastStrain


def _strain(db):
    strain = YeastStrain(name="Fermentis US-05", laboratory="Fermentis", form="Dry")
    db.add(strain)
    db.commit()
    return strain


def test_the_two_ends_are_declared_as_one_relationship():
    """The declaration itself, because that is what silences the warning."""
    relationships = sa_inspect(YeastHarvest).relationships
    assert relationships["child_harvests"].back_populates == "parent_harvest"
    assert relationships["parent_harvest"].back_populates == "child_harvests"


def test_a_repitch_appears_on_both_ends(db_session):
    """Generation 2 harvested from generation 1 - the real brewing case."""
    strain = _strain(db_session)
    first = YeastHarvest(
        yeast_strain_id=strain.id, generation=1, quantity_harvested=250.0
    )
    db_session.add(first)
    db_session.commit()

    second = YeastHarvest(
        yeast_strain_id=strain.id,
        generation=2,
        quantity_harvested=200.0,
        parent_harvest_id=first.id,
    )
    db_session.add(second)
    db_session.commit()

    db_session.refresh(first)
    assert second.parent_harvest is first
    assert [h.id for h in first.child_harvests] == [second.id]
    assert first.parent_harvest is None


def test_appending_a_child_sets_the_parent_link(db_session):
    """What ``back_populates`` buys: assigning either end writes the FK once."""
    strain = _strain(db_session)
    parent = YeastHarvest(
        yeast_strain_id=strain.id, generation=1, quantity_harvested=250.0
    )
    child = YeastHarvest(
        yeast_strain_id=strain.id, generation=2, quantity_harvested=180.0
    )
    parent.child_harvests.append(child)
    db_session.add(parent)
    db_session.commit()

    assert child.parent_harvest_id == parent.id
    assert child.parent_harvest is parent
