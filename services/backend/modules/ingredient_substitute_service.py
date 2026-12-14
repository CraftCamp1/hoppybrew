"""Ingredient substitute service layer (#313).

Substitute groups (ingredients that can stand in for each other, such as one
pilsner malt per maltster) and their entries: group and entry create / read /
update / delete, the group summaries with their entry counts and
manufacturer lists, the search over group names, entry names and
manufacturers, the manufacturer list, and the bulk import that skips what is
already there. Extracted from ``api/endpoints/ingredient_substitutes.py``,
which now only parses requests, calls in here and maps the errors below to
HTTP (the "thin routers + service layer" pattern; see
``docs/architecture/service-layer.md``).

Functions take an explicit ``Session`` and import nothing from FastAPI. A
refusal is one of the small exception classes below; its ``detail`` is the
text the endpoint has always answered with.
"""

from __future__ import annotations

from typing import List, Optional, Tuple

from sqlalchemy.orm import Session

from Database.Models.Ingredients.ingredient_substitutes import (
    IngredientSubstituteGroup,
    IngredientSubstituteEntry,
)
from Database.Schemas.ingredient_substitutes import (
    SubstituteGroupCreate,
    SubstituteGroupUpdate,
    SubstituteGroupSummary,
    SubstituteEntryCreate,
    SubstituteEntryUpdate,
    IngredientTypeEnum,
    BulkSubstituteImport,
)


class SubstituteError(Exception):
    """A request the substitute service refuses; ``detail`` is the message."""

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class SubstituteGroupNotFound(SubstituteError):
    def __init__(self):
        super().__init__("Substitute group not found")


class SubstituteGroupExists(SubstituteError):
    """Another group has this name for this ingredient type (#630)."""

    def __init__(self, name: str, ingredient_type: str):
        super().__init__(
            f"A {ingredient_type} substitute group named '{name}' already exists"
        )


class SubstituteEntryNotFound(SubstituteError):
    def __init__(self):
        super().__init__("Entry not found")


def group_summary(group: IngredientSubstituteGroup) -> SubstituteGroupSummary:
    """A group with its entry count and sorted, distinct manufacturers."""
    manufacturers = list(set(
        entry.manufacturer for entry in group.entries
        if entry.manufacturer
    ))
    return SubstituteGroupSummary(
        id=group.id,
        name=group.name,
        ingredient_type=group.ingredient_type,
        ebc_min=group.ebc_min,
        ebc_max=group.ebc_max,
        description=group.description,
        entry_count=len(group.entries),
        manufacturer_list=sorted(manufacturers),
        is_active=group.is_active,
    )


# =============================================================================
# Substitute Groups
# =============================================================================


def list_groups(
    db: Session,
    ingredient_type: Optional[IngredientTypeEnum] = None,
    search: Optional[str] = None,
    skip: int = 0,
    limit: int = 100,
) -> List[SubstituteGroupSummary]:
    """
    List all active substitute groups with summary info, by name.
    Optionally filter by ingredient type or search by name.
    """
    query = db.query(IngredientSubstituteGroup)

    if ingredient_type:
        query = query.filter(
            IngredientSubstituteGroup.ingredient_type == ingredient_type.value
        )

    if search:
        query = query.filter(
            IngredientSubstituteGroup.name.ilike(f"%{search}%")
        )

    query = query.filter(IngredientSubstituteGroup.is_active.is_(True))
    query = query.order_by(IngredientSubstituteGroup.name)

    groups = query.offset(skip).limit(limit).all()

    # Build summary with entry counts and manufacturer lists
    return [group_summary(group) for group in groups]


def get_group(db: Session, group_id: int) -> IngredientSubstituteGroup:
    """Get a substitute group with all its entries."""
    group = db.query(IngredientSubstituteGroup).filter(
        IngredientSubstituteGroup.id == group_id
    ).first()

    if not group:
        raise SubstituteGroupNotFound()

    return group


def _find_group(
    db: Session, name: str, ingredient_type: str
) -> Optional[IngredientSubstituteGroup]:
    """The group with this exact name and type, if any: the pair the bulk
    import reuses a group on, and that create and update keep unique."""
    return db.query(IngredientSubstituteGroup).filter(
        IngredientSubstituteGroup.name == name,
        IngredientSubstituteGroup.ingredient_type == ingredient_type,
    ).first()


def create_group(
    db: Session, group_data: SubstituteGroupCreate
) -> IngredientSubstituteGroup:
    """
    Create a new substitute group, optionally with entries. A second group
    with the same name and type is refused (#630).
    """
    if _find_group(db, group_data.name, group_data.ingredient_type.value):
        raise SubstituteGroupExists(
            group_data.name, group_data.ingredient_type.value)

    # Create the group
    group = IngredientSubstituteGroup(
        name=group_data.name,
        ingredient_type=group_data.ingredient_type.value,
        ebc_min=group_data.ebc_min,
        ebc_max=group_data.ebc_max,
        description=group_data.description,
        notes=group_data.notes,
        is_active=group_data.is_active,
    )
    db.add(group)
    db.flush()  # Get the ID

    # Add entries if provided
    if group_data.entries:
        for entry_data in group_data.entries:
            entry = IngredientSubstituteEntry(
                group_id=group.id,
                name=entry_data.name,
                manufacturer=entry_data.manufacturer,
                supplier_product_id=entry_data.supplier_product_id,
                library_fermentable_id=entry_data.library_fermentable_id,
                library_hop_id=entry_data.library_hop_id,
                library_yeast_id=entry_data.library_yeast_id,
                library_misc_id=entry_data.library_misc_id,
                ebc_value=entry_data.ebc_value,
                notes=entry_data.notes,
                is_verified=entry_data.is_verified,
            )
            db.add(entry)

    db.commit()
    db.refresh(group)
    return group


def update_group(
    db: Session, group_id: int, group_data: SubstituteGroupUpdate
) -> IngredientSubstituteGroup:
    """Update a substitute group. A name or type that makes it another
    group's twin is refused before anything changes (#630)."""
    group = get_group(db, group_id)

    # Update fields
    update_data = group_data.model_dump(exclude_unset=True)
    if "name" in update_data or "ingredient_type" in update_data:
        name = update_data.get("name", group.name)
        new_type = update_data.get("ingredient_type")
        ingredient_type = new_type.value if new_type else group.ingredient_type
        twin = _find_group(db, name, ingredient_type)
        if twin is not None and twin.id != group.id:
            raise SubstituteGroupExists(name, ingredient_type)
    for key, value in update_data.items():
        if key == "ingredient_type" and value:
            setattr(group, key, value.value)
        else:
            setattr(group, key, value)

    db.commit()
    db.refresh(group)
    return group


def delete_group(db: Session, group_id: int) -> None:
    """Delete a substitute group and all its entries."""
    group = get_group(db, group_id)

    db.delete(group)
    db.commit()


# =============================================================================
# Substitute Entries
# =============================================================================


def list_entries(db: Session, group_id: int) -> List[IngredientSubstituteEntry]:
    """List all entries in a substitute group."""
    return get_group(db, group_id).entries


def add_entry(
    db: Session, group_id: int, entry_data: SubstituteEntryCreate
) -> IngredientSubstituteEntry:
    """Add a new entry to a substitute group. The group is the one in the
    path; a ``group_id`` in the body is ignored."""
    get_group(db, group_id)

    entry = IngredientSubstituteEntry(
        group_id=group_id,
        name=entry_data.name,
        manufacturer=entry_data.manufacturer,
        supplier_product_id=entry_data.supplier_product_id,
        library_fermentable_id=entry_data.library_fermentable_id,
        library_hop_id=entry_data.library_hop_id,
        library_yeast_id=entry_data.library_yeast_id,
        library_misc_id=entry_data.library_misc_id,
        ebc_value=entry_data.ebc_value,
        notes=entry_data.notes,
        is_verified=entry_data.is_verified,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry


def get_entry(db: Session, entry_id: int) -> IngredientSubstituteEntry:
    entry = db.query(IngredientSubstituteEntry).filter(
        IngredientSubstituteEntry.id == entry_id
    ).first()

    if not entry:
        raise SubstituteEntryNotFound()

    return entry


def update_entry(
    db: Session, entry_id: int, entry_data: SubstituteEntryUpdate
) -> IngredientSubstituteEntry:
    """Update a substitute entry."""
    entry = get_entry(db, entry_id)

    update_data = entry_data.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(entry, key, value)

    db.commit()
    db.refresh(entry)
    return entry


def delete_entry(db: Session, entry_id: int) -> None:
    """Delete a substitute entry."""
    entry = get_entry(db, entry_id)

    db.delete(entry)
    db.commit()


# =============================================================================
# Search, manufacturers, bulk import
# =============================================================================


def search_groups(
    db: Session,
    query: str,
    ingredient_type: Optional[IngredientTypeEnum] = None,
) -> List[SubstituteGroupSummary]:
    """
    Search for active substitute groups by group name, or by the name or
    manufacturer of one of their entries. Summaries, by name.
    """
    search_query = db.query(IngredientSubstituteGroup).filter(
        IngredientSubstituteGroup.is_active.is_(True)
    )

    if ingredient_type:
        search_query = search_query.filter(
            IngredientSubstituteGroup.ingredient_type == ingredient_type.value
        )

    # Search in group names
    groups_by_name = search_query.filter(
        IngredientSubstituteGroup.name.ilike(f"%{query}%")
    ).all()

    # Also search in entry names and manufacturers
    groups_by_entry = db.query(IngredientSubstituteGroup).join(
        IngredientSubstituteEntry
    ).filter(
        IngredientSubstituteGroup.is_active.is_(True),
        (IngredientSubstituteEntry.name.ilike(f"%{query}%")) |
        (IngredientSubstituteEntry.manufacturer.ilike(f"%{query}%"))
    )

    if ingredient_type:
        groups_by_entry = groups_by_entry.filter(
            IngredientSubstituteGroup.ingredient_type == ingredient_type.value
        )

    groups_by_entry = groups_by_entry.all()

    # Combine and deduplicate
    all_groups = {g.id: g for g in groups_by_name}
    all_groups.update({g.id: g for g in groups_by_entry})

    # Build summaries
    summaries = [group_summary(group) for group in all_groups.values()]

    return sorted(summaries, key=lambda x: x.name)


def list_manufacturers(
    db: Session, ingredient_type: Optional[IngredientTypeEnum] = None
) -> List[str]:
    """Every distinct manufacturer in the active groups, sorted. An inactive
    group's entries are left out, as its group is from the list (#630)."""
    query = (
        db.query(IngredientSubstituteEntry.manufacturer)
        .join(IngredientSubstituteGroup)
        .filter(IngredientSubstituteGroup.is_active.is_(True))
        .distinct()
    )

    if ingredient_type:
        query = query.filter(
            IngredientSubstituteGroup.ingredient_type == ingredient_type.value
        )

    manufacturers = [m[0] for m in query.all() if m[0]]
    return sorted(manufacturers)


def bulk_import(db: Session, data: BulkSubstituteImport) -> Tuple[int, int]:
    """
    Bulk import substitution groups with entries; one commit at the end.

    A group with the same name and type is reused, and an entry is skipped
    when its group already has one from the same manufacturer. Returns
    ``(groups_created, entries_created)``.
    """
    created_groups = 0
    created_entries = 0

    for group_data in data.groups:
        # Check if group already exists
        existing = _find_group(
            db, group_data.name, group_data.ingredient_type.value)

        if existing:
            group = existing
        else:
            group = IngredientSubstituteGroup(
                name=group_data.name,
                ingredient_type=group_data.ingredient_type.value,
                ebc_min=group_data.ebc_min,
                ebc_max=group_data.ebc_max,
                description=group_data.description,
                notes=group_data.notes,
                is_active=group_data.is_active,
            )
            db.add(group)
            db.flush()
            created_groups += 1

        # Add entries
        if group_data.entries:
            for entry_data in group_data.entries:
                # Check if entry already exists for this manufacturer
                existing_entry = db.query(IngredientSubstituteEntry).filter(
                    IngredientSubstituteEntry.group_id == group.id,
                    IngredientSubstituteEntry.manufacturer == entry_data.manufacturer,
                ).first()

                if not existing_entry:
                    entry = IngredientSubstituteEntry(
                        group_id=group.id,
                        name=entry_data.name,
                        manufacturer=entry_data.manufacturer,
                        ebc_value=entry_data.ebc_value,
                        notes=entry_data.notes,
                        is_verified=entry_data.is_verified,
                    )
                    db.add(entry)
                    created_entries += 1

    db.commit()

    return created_groups, created_entries
