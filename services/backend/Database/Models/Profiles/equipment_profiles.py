from sqlalchemy import (
    Column,
    Integer,
    String,
    Boolean,
    Float,
    ForeignKey,
    JSON,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from database import Base


class EquipmentProfiles(Base):
    """One row per piece of brewing hardware (#451).

    The owner's report, which is the whole specification: *"for the Equipment
    Profiles, i see we have several identical profiles, like `Kettle 70L`
    this should only be 1 type since this is mearly a single pot. [...]
    the batch size has nothing to do with the hardware. a 70 liter pot can take
    up to 70 liters."*

    Before #451 a row here mixed three unrelated kinds of fact, and that mix
    was the entire cause of the duplicates:

        the hardware     name, max_volume, tun_volume, tun_weight,
                         tun_specific_heat, evap_rate, trub_chiller_loss,
                         lauter_deadspace, top_up_*, hop_utilization,
                         calc_boil_volume, image_url, heat_profile, notes
        the recipe       batch_size, boil_size, boil_time   <- removed
        a brew day       brewhouse_efficiency, mash_efficiency

    The middle row is gone. It was provably redundant: measured over all 40
    rows on live, ``batch_size`` equalled the owning recipe's in **40/40** and
    ``boil_time`` in **40/40**, while ``boil_size`` was the recipe's value
    truncated to a whole number -- residue of the Integer columns #220 widened.
    They held nothing the recipe did not, and they were the only thing that
    made two copies of one pot look different, so the Brewfather importer's
    value-match never succeeded and it wrote ``Kettle 70L (7)``
    instead. 40 recipes, 40 rows, 5 pots.

    ``max_volume`` is the number that was missing entirely: how much the vessel
    holds. It is what makes a profile describe a pot rather than a plan, and it
    is what lets the app say a 60 L boil will not fit a 40 L kettle.

    The efficiencies stay, even though they are a measurement rather than a
    property of the steel, because a brewhouse does have a characteristic
    efficiency and it is a useful default. They are nullable and read as "not
    set" when they are not known -- never as 0.

    **A profile belongs to no recipe.** (It does have an owner account since
    #447 -- ``owner_id`` below -- which is a different question.) It used to
    carry ``recipe_id``, so a profile belonged to one recipe and every recipe
    needed its own copy; the link now runs the right way round as
    ``recipes.equipment_id`` and
    ``batches.equipment_id``, both ``ON DELETE SET NULL``. Dropping
    ``recipe_id`` also takes this table out of ``recipe_ownership``'s detach
    list, which existed (#411 note 7) precisely because a library row was
    masquerading as a recipe-owned one.

    Relationships:

    - ONE equipment profile can be used by ZERO or MANY recipes
    - ONE equipment profile can be used by ZERO or MANY batches
    - ONE equipment profile is owned by ZERO or ONE user (``owner_id``, #447)
    """

    __tablename__ = "equipment"
    __table_args__ = (UniqueConstraint("name", name="uq_equipment_name"),)
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=True)
    version = Column(Integer, nullable=True)

    # How much the vessel holds, in litres (#451). The defining number of a
    # pot: a 70 L kettle takes up to 70 L, whatever size batch goes in it.
    max_volume = Column(Float, nullable=True)

    # Fractional physical quantities: volumes, weights, specific heat, rates.
    # These were Integer, so 8.5 L was silently truncated to 8 on insert while
    # the equivalent Recipes columns were already Float. Issue #220.
    tun_volume = Column(Float, nullable=True)
    tun_weight = Column(Float, nullable=True)
    tun_specific_heat = Column(Float, nullable=True)
    top_up_water = Column(Float, nullable=True)
    trub_chiller_loss = Column(Float, nullable=True)
    evap_rate = Column(Float, nullable=True)
    calc_boil_volume = Column(Boolean, nullable=True)
    lauter_deadspace = Column(Float, nullable=True)
    top_up_kettle = Column(Float, nullable=True)
    hop_utilization = Column(Float, nullable=True)
    notes = Column(String(255), nullable=True)
    display_tun_volume = Column(String(255), nullable=True)
    display_tun_weight = Column(String(255), nullable=True)
    display_top_up_water = Column(String(255), nullable=True)
    display_trub_chiller_loss = Column(String(255), nullable=True)
    display_lauter_deadspace = Column(String(255), nullable=True)
    display_top_up_kettle = Column(String(255), nullable=True)

    # Optional thumbnail URL. 2048 to accommodate longer hosted-image URLs
    # (cloud storage signed URLs, etc.). Issue #43.
    image_url = Column(String(2048), nullable=True)

    # Efficiency tracking
    brewhouse_efficiency = Column(Float, nullable=True)
    mash_efficiency = Column(Float, nullable=True)

    # Learned heat behaviour of this brew gear, accumulated from brew-day actuals
    # (issue #66). Shape: {"ramps": {"<targetTempC>": {"avgMin": float, "n": int}},
    # "updatedAt": iso}. Each brew day records how long the gear actually took to
    # climb to each step temp; the running average pre-fills future batches' ramps.
    heat_profile = Column(JSON, nullable=True)

    # Who set this profile up on this install (#447). The same column as
    # ``recipes.owner_id`` (#444), for the same reasons: nullable, because an
    # install with AUTH_ENABLED off has no signed-in user and every row that
    # predates the column is unowned until an admin adopts it
    # (``POST /users/{id}/adopt-unowned-profiles``); RESTRICT, so deleting an
    # account can neither take the profile with it nor quietly un-own it.
    #
    # It records, it does not restrict: every signed-in user still reads and
    # edits every profile, as before.
    #
    # ``lazy="joined"`` rather than a per-endpoint ``joinedload`` as on recipes
    # and batches: a profile is serialised from more places than its own
    # router (``Recipe.equipment`` embeds this one, and a delete can answer
    # with the row it just deleted, when nothing can be lazy-loaded any more),
    # and a many-to-one join cannot multiply rows. The same on all four.
    owner_id = Column(
        Integer,
        ForeignKey("user.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    owner = relationship("Users", foreign_keys=[owner_id], lazy="joined")

    # Relationships. Both sides point *at* this row; the profile owns nothing.
    recipes = relationship("Recipes", back_populates="equipment")
    batches = relationship("Batches", back_populates="equipment_profile")
