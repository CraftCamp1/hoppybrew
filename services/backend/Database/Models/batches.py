# services/backend/Database/Models/batches.py

from sqlalchemy import (
    CheckConstraint,
    Column,
    Date,
    Integer,
    SmallInteger,
    String,
    ForeignKey,
    Float,
    Index,
    JSON,
    Text,
)
from sqlalchemy.orm import relationship
from database import Base
from Database.enums import BatchStatus as BatchStatusEnum
from Database.enums import (
    BEVERAGE_TYPE_LENGTH,
    BEVERAGE_TYPES,
    CARBONATION_METHODS,
    DEFAULT_BEVERAGE_TYPE,
    PACKAGE_TYPES,
    PRIMING_SUGAR_TYPES,
    TASTE_RATING_MAX,
    TASTE_RATING_MIN,
    in_list,
    nullable_between,
    nullable_in_list,
)
from Database.timestamps import UTCDateTime, utc_now


_STATUS_IN_LIST = ", ".join(f"'{s.value}'" for s in BatchStatusEnum)


class Batches(Base):
    __tablename__ = "batches"
    __table_args__ = (
        Index("ix_batches_recipe_id", "recipe_id"),
        Index("ix_batches_recipe_id_batch_number", "recipe_id", "batch_number"),
        Index("ix_batches_status", "status"),
        # status was free text, so any bulk update or import could persist a
        # value the workflow state machine does not recognise. The allowed set
        # is generated from the one BatchStatus definition so the constraint
        # cannot drift from Python. Issue #227.
        CheckConstraint(f"status IN ({_STATUS_IN_LIST})", name="ck_batches_status"),
        # Indexed: the batch list and the profile hubs filter on these FKs.
        # Issue #225.
        Index("ix_batches_equipment_id", "equipment_id"),
        Index("ix_batches_source_water_profile_id", "source_water_profile_id"),
        Index("ix_batches_target_water_profile_id", "target_water_profile_id"),
        Index("ix_batches_fermentation_profile_id", "fermentation_profile_id"),
        # Packaging (#399). Each closed-set column gets the same
        # treatment status got in #227: a CHECK generated from the one Python
        # definition, so a bulk update or an import cannot persist a value the
        # app has no meaning for. All three columns are nullable -- 33 of 34
        # live batches predate the packaging form -- hence the IS NULL arm.
        CheckConstraint(
            nullable_in_list("package_type", PACKAGE_TYPES),
            name="ck_batches_package_type",
        ),
        CheckConstraint(
            nullable_in_list("carbonation_method", CARBONATION_METHODS),
            name="ck_batches_carbonation_method",
        ),
        CheckConstraint(
            nullable_in_list("priming_sugar_type", PRIMING_SUGAR_TYPES),
            name="ck_batches_priming_sugar_type",
        ),
        # Complete (#368 T7d). The rating is 0-100 and **1 is the
        # floor, not 0**: on a 0-100 scale a stored 0 cannot be told apart from
        # "never rated", and the house rule is that a missing value is never
        # shown as 0. NULL is the one representation of unrated, and the CHECK
        # is what keeps it the only one -- including against the bulk updates
        # and imports that are the reason ``ck_batches_status`` exists (#227).
        CheckConstraint(
            nullable_between("taste_rating", TASTE_RATING_MIN, TASTE_RATING_MAX),
            name="ck_batches_taste_rating",
        ),
        CheckConstraint(
            in_list("beverage_type", BEVERAGE_TYPES),
            name="ck_batches_beverage_type",
        ),
    )
    id = Column(Integer, primary_key=True, index=True)
    batch_name = Column(String, nullable=False)
    batch_number = Column(Integer, nullable=False)
    batch_size = Column(Float, nullable=False)
    status = Column(String(50), default=BatchStatusEnum.PLANNING.value, nullable=False)
    # What the batch makes: one of ``Database.enums.BEVERAGE_TYPES``
    # (docs/beverage-types.md). Taken from the recipe when the batch is
    # created (``batch_service.create_batch``) and never changed afterwards:
    # no request body has a key for it, so a request that names it is a 422.
    #
    # The batch's ``is_batch`` recipe copy carries the same value, so this is
    # a second copy of one fact -- kept here because the lists, the dashboard
    # and every filter read the ``batches`` row, and because neither copy can
    # change once written, there is nothing for the two to drift on.
    #
    # Never NULL; both defaults are here for the reason they are on
    # ``recipes.beverage_type``.
    beverage_type = Column(
        String(BEVERAGE_TYPE_LENGTH),
        nullable=False,
        default=DEFAULT_BEVERAGE_TYPE,
        server_default=DEFAULT_BEVERAGE_TYPE,
    )
    created_at = Column(UTCDateTime(), default=utc_now)
    updated_at = Column(UTCDateTime(), default=utc_now, onupdate=utc_now)
    brewer = Column(String, nullable=False)
    brew_date = Column(UTCDateTime(), nullable=False)
    # Persisted yeast pitching calculator settings / UI state (frontend-managed)
    yeast_calc_settings = Column(JSON, nullable=True)
    # Raw Brewfather batch metadata captured on import (events, devices, measured
    # OG/FG/ABV, boil steps, carbonation, etc.). Kept separate from
    # yeast_calc_settings so the yeast calculator state isn't clobbered.
    brewfather_data = Column(JSON, nullable=True)
    # Maps ingredient names to supplier product IDs: {"fermentable": {"Pale Malt": 12}, "hop": {...}}
    ingredient_sourcing = Column(JSON, nullable=True)
    # Guided brew-day workflow state (stage, checklist, timer timestamps, pH
    # readings, etc.) — durable so a multi-hour brew survives reloads / devices.
    brew_day_state = Column(JSON, nullable=True)

    # The batch's general notes (#403, T8). Added by ``0069``, backfilled from
    # ``brewfather_data.notes.batchNotes`` by ``0070`` onto 6 rows.
    #
    # The planning card has had a notes box since it was written, and until
    # this column existed the box saved into nothing at all: ``BatchUpdate``
    # had no ``notes`` field, so pydantic dropped the key, the request returned
    # 200, and the next page load showed an empty box.
    #
    # Distinct from ``conditioning_notes``, which is the conditioning phase's
    # own record, and from ``batch_logs``, which is a timestamped stream of
    # entries. This is the one free-text field that belongs to the batch as a
    # whole -- what Brewfather calls ``batchNotes`` -- and it is what the
    # planning box was always reaching for.
    notes = Column(Text, nullable=True)

    # ------------------------------------------------------------------
    # Conditioning (#368 T7c; design note 2.1 and 3.2). 4 nullable
    # columns, added by ``0066``.
    # ------------------------------------------------------------------
    # The phase recorded nothing at all before this: its card was a sentence
    # and a button, and the only durable trace a conditioning batch left was
    # the workflow-history row that put it there.
    #
    # ``conditioning_start_date`` is defaulted to today by the validated status
    # transition when a batch enters conditioning with it empty -- in the
    # server, so no client path can forget it -- and never overwritten once it
    # has a value. Editable afterwards through ``PUT /batches/{id}``.
    #
    # ``planned_packaging_date`` is the "Package / Keg" calendar event for a
    # batch that has not been packaged yet, and it is authoritative over the
    # ``keg_day`` milestone task: the write path upserts that task to match,
    # but only while ``packaging_date`` is still NULL, because an actual
    # packaging date always wins (design note 4.2 part 3).
    #
    # Cold crash, dry hop and fining deliberately get no columns. The first two
    # are ``batch_tasks`` milestones already -- the table that drives the
    # calendar and the schedule editor -- and fining goes in the notes.
    conditioning_start_date = Column(Date, nullable=True)
    conditioning_temp_c = Column(Float, nullable=True)
    # When the yeast was pitched (``0074``, batch 34, 7 Dec 2026): the moment
    # the fermentation profile's steps are counted from, so the page can say
    # which step is *now*. Set by the validated status transition into
    # ``fermenting`` when empty, like ``conditioning_start_date`` above, and
    # editable through ``PUT /batches/{id}`` because the button and the pitch
    # are not always the same moment (batch 34: 8 hours apart, the yeast had
    # to be bought first). A full timestamp rather than a date: a 1-day ramp
    # started at 18:45 ends at 18:45 the next day, not at midnight.
    fermentation_started_at = Column(UTCDateTime(), nullable=True)
    planned_packaging_date = Column(Date, nullable=True)
    conditioning_notes = Column(Text, nullable=True)

    # ------------------------------------------------------------------
    # Packaging (#399; design note 3.2). 14 nullable columns.
    # ------------------------------------------------------------------
    # Every one of these existed only inside ``brewfather_data`` before
    # ``0064``/``0065``: the packaging date as epoch milliseconds, the
    # carbonation method as Brewfather's own words, the rest as a thin
    # scattering of ``measured*`` keys. They are columns rather than more JSON
    # because each one carries a unit, and a unit in a JSON blob is a unit
    # nobody can check -- ``carbonation.force`` took a reverse-engineered
    # calculation to establish as psi.
    #
    # Deliberately absent: the resulting volumes of CO2. See ``co2_volumes``.
    packaging_date = Column(Date, nullable=True)
    package_type = Column(String(16), nullable=True)
    # Differs from ``batch_size`` by transfer losses, and it is the volume the
    # priming calculation needs -- not the volume that went into the fermenter.
    packaged_volume_l = Column(Float, nullable=True)
    measured_og = Column(Float, nullable=True)
    measured_fg = Column(Float, nullable=True)
    # The one deliberately stored derived value. ABV should come from OG and
    # FG, and for anything packaged through the form it does; but live has ABV
    # on 33 rows and FG on 4, so for 29 imported batches there is nothing to
    # derive it from. Written from OG/FG when both are present, overridable by
    # hand (a refractometer or a lab figure legitimately differs).
    measured_abv = Column(Float, nullable=True)
    carbonation_method = Column(String(16), nullable=True)
    target_co2_volumes = Column(Float, nullable=True)
    priming_sugar_type = Column(String(16), nullable=True)
    priming_sugar_g = Column(Float, nullable=True)
    # Required to re-derive the result, not decoration: without the beer
    # temperature the residual-CO2 term is lost and the achieved volumes can
    # never be recomputed from the record.
    priming_temp_c = Column(Float, nullable=True)
    carb_pressure_psi = Column(Float, nullable=True)
    carb_temp_c = Column(Float, nullable=True)
    ready_to_drink_date = Column(Date, nullable=True)
    # The CO2 already in the beer when it was kegged or bottled, in volumes
    # (``0098``): the brewer's own figure for where the conditioning page's
    # carbonation estimate starts. NULL, on every batch until somebody sets
    # it, means "use the estimate" (``modules/carbonation_estimate``). Not one
    # of the packaging record's fields: ``record_packaging`` rewrites those
    # together, and this one is set afterwards on the conditioning page.
    packaged_co2_volumes = Column(Float, nullable=True)

    # ------------------------------------------------------------------
    # Brew-day volumes (#457). 4 nullable columns, added by ``0082``.
    # ------------------------------------------------------------------
    # The volume at each step of the brew day, in litres, entered as it is
    # measured. With ``packaged_volume_l`` above they make a chain of five,
    # and every loss is the difference between two neighbours -- see
    # ``modules/brew_losses.py`` and ``brew_losses`` below. Float like
    # ``packaged_volume_l`` and ``batch_size``, which they are subtracted from.
    #
    # Nothing is backfilled: no volume was ever measured at these steps, and a
    # number invented for one would be the 0 L evaporation the Brewfather
    # import produced, again.
    #
    # Strike plus sparge: everything that went into the mash.
    water_in_volume_l = Column(Float, nullable=True)
    # Into the kettle, before the boil.
    pre_boil_volume_l = Column(Float, nullable=True)
    # In the kettle at the end of the boil.
    post_boil_volume_l = Column(Float, nullable=True)
    # Into the fermenter.
    fermenter_volume_l = Column(Float, nullable=True)

    # ------------------------------------------------------------------
    # Inside the steps (#457), added by ``0094``. All nullable, nothing
    # backfilled.
    # ------------------------------------------------------------------
    # What stayed behind in the kettle after the transfer: splits the kettle
    # loss into trub and "chiller, hoses and transfer".
    kettle_left_volume_l = Column(Float, nullable=True)
    # What stayed behind in the fermenter after packaging: the sludge.
    fermenter_left_volume_l = Column(Float, nullable=True)
    # A spill, and the step it happened at (mash / boil / kettle / ferment;
    # the mash when NULL). Taken out of that step, so an accident is not
    # averaged into the gear's figures.
    spilled_volume_l = Column(Float, nullable=True)
    spilled_step = Column(String(16), nullable=True)
    # Specific gravity in the kettle before the boil: the mash efficiency
    # measured where it happens.
    pre_boil_gravity = Column(Float, nullable=True)

    # ------------------------------------------------------------------
    # Complete (#368 T7d; design note 2.4 and 3.2). 2 nullable columns.
    # ------------------------------------------------------------------
    # The tasting record. It existed only inside ``brewfather_data.notes`` --
    # ``tasteNotes`` on 10 live batches, ``tasteRating`` on 9 -- and was
    # displayed nowhere at all, which made the whole point of finishing a batch
    # invisible in the app that tracked it. ``0067`` adds the columns and
    # ``0068`` copies those values across.
    #
    # ``taste_rating`` is **0-100, not 1-5**, because that is the scale
    # Brewfather stored and the original install's ratings are on it.
    # ``SmallInteger`` rather than ``Float``: a rating is a whole
    # number out of a hundred, and a stored 83.47 would be a false precision
    # about a judgement made by tasting a beer.
    #
    # ``batchNotes`` (6 live rows) deliberately has no home here. ``batches``
    # has no general notes column, and inventing one in the complete phase
    # would overlap ``conditioning_notes`` for no gain -- it is #403.
    #
    # Since ``0105`` a batch has any number of dated tastings (``Tasting``) and
    # these three are a copy of the latest, for whatever reads only the batch.
    # ``modules/tasting_service.py`` is the only code that writes them.
    taste_notes = Column(Text, nullable=True)
    taste_rating = Column(SmallInteger, nullable=True)
    # The flavours picked for the tasting (``0103``): a JSON list of keys from
    # ``Database.flavours``, in the order they were picked. NULL when none
    # were; ``none_as_null`` keeps Python's None from becoming a JSON ``null``.
    # Only the keys: the words are the frontend's and may change.
    taste_flavours = Column(JSON(none_as_null=True), nullable=True)

    @property
    def co2_volumes(self):
        """Volumes of CO2 in the packaged beer, derived on read and never stored.

        Storing this would let it drift away from the inputs that justify it,
        which is precisely the class of bug #397 and #398 were: a carbonation
        number that no longer follows from anything. So it is computed here,
        from the stored inputs, in the one place every consumer reads -- the
        packaging card, the batch list and the API all get the same number
        because there is only one.

        ``None``, never 0, when the record cannot support an answer: a missing
        input, an unknown method, or a value the calculators would refuse. A
        historic row renders "not recorded" rather than a flat beer.
        """
        from modules.brewing_calculations import (
            co2_volumes_from_pressure,
            co2_volumes_from_priming,
        )

        try:
            if self.carbonation_method == "priming":
                if None in (
                    self.packaged_volume_l,
                    self.priming_sugar_g,
                    self.priming_temp_c,
                    self.priming_sugar_type,
                ):
                    return None
                return co2_volumes_from_priming(
                    self.packaged_volume_l,
                    self.priming_sugar_g,
                    self.priming_temp_c,
                    self.priming_sugar_type,
                )
            if self.carbonation_method == "forced":
                if None in (self.carb_pressure_psi, self.carb_temp_c):
                    return None
                return co2_volumes_from_pressure(
                    self.carb_pressure_psi, self.carb_temp_c
                )
        except (ValueError, TypeError):
            # A stored value outside what the fit can invert. The request
            # schema refuses those on the way in, so this only catches rows
            # written before that schema existed or by hand in SQL.
            return None
        return None

    @property
    def brew_losses(self):
        """Where the wort went, derived on read from the brew-day volumes (#457).

        Never stored, for the reason ``co2_volumes`` is not: a stored
        difference drifts from the two numbers it came from. A loss whose
        volumes are not both recorded is "not recorded", never 0; a pair where
        more came out than went in is flagged inconsistent rather than shown
        as a negative loss. See ``modules/brew_losses.py``.
        """
        from modules.brew_losses import derive_for_batch

        return derive_for_batch(self)

    @property
    def as_brewed(self):
        """The recipe's figures re-worked from what was measured, derived on read.

        Where the beer is heading: the FG at the recipe's attenuation from the
        measured OG, the ABV from those two, and the bitterness and colour
        moved by the volume actually made. See ``modules/as_brewed.py``.
        """
        from modules.as_brewed import derive_for_batch

        return derive_for_batch(self)

    @property
    def planned_og_basis(self):
        """The recipe copy's OG and efficiency, and the kettle sugar's share of it (#457).

        What the batch planner needs to show the OG at the brewhouse
        efficiency the pot measured, beside the recipe's own. Derived on read
        from the batch's own grain bill; nothing here is stored or changes the
        recipe. See ``modules/brew_losses.py::planned_og_basis``.
        """
        from modules.brew_losses import planned_og_basis_for_batch

        return planned_og_basis_for_batch(self)

    @property
    def finishing(self):
        """A cider's after-fermentation steps and the ABV they leave; None for beer.

        Derived on read from the batch's ``stabilise`` and ``back_sweeten``
        step records, its back-sweetening rows (``inventory_fermentables``
        with the stage ``must.BACK_SWEETEN_STAGE``) and its measured
        gravities. See ``modules/must.py::finishing_for_batch``.
        """
        from modules.must import finishing_for_batch

        return finishing_for_batch(self)

    # Relationships:

    recipe_id = Column(
        Integer,
        ForeignKey("recipes.id"),
        nullable=False,
    )
    recipe = relationship("Recipes", back_populates="batches")

    # Who brewed this batch on this install (#444). See the long note on
    # ``Recipes.owner_id``: nullable for auth-off installs and for rows that
    # predate the column, and RESTRICT rather than SET NULL so deleting an
    # account cannot quietly un-own the brewing history. A batch and the
    # ``is_batch`` recipe snapshot it creates always share an owner.
    #
    # An account, by FK -- unlike the free-text
    # ``stock_transactions.created_by`` (#446).
    owner_id = Column(
        Integer,
        ForeignKey("user.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    owner = relationship("Users", foreign_keys=[owner_id])

    # SET NULL like every sibling batch->profile FK: deleting a shared
    # equipment profile should clear the reference, not block the delete.
    # Issue #223.
    equipment_id = Column(
        Integer, ForeignKey("equipment.id", ondelete="SET NULL"), nullable=True
    )
    equipment_profile = relationship("EquipmentProfiles", back_populates="batches")

    # Reusable profiles (selected per batch)
    mash_profile_id = Column(
        Integer, ForeignKey("mash.id", ondelete="SET NULL"), nullable=True
    )
    # Legacy single water profile selection (treated as target profile in the UI).
    water_profile_id = Column(Integer, ForeignKey("water.id", ondelete="SET NULL"), nullable=True)
    # New split model: source (what you start with) and target (style profile you aim for).
    source_water_profile_id = Column(
        Integer, ForeignKey("water.id", ondelete="SET NULL"), nullable=True
    )
    target_water_profile_id = Column(
        Integer, ForeignKey("water.id", ondelete="SET NULL"), nullable=True
    )
    fermentation_profile_id = Column(
        Integer,
        ForeignKey("fermentation_profiles.id", ondelete="SET NULL"),
        nullable=True,
    )
    mash_profile = relationship("MashProfiles")
    water_profile = relationship("WaterProfiles", foreign_keys=[water_profile_id])
    source_water_profile = relationship(
        "WaterProfiles", foreign_keys=[source_water_profile_id]
    )
    target_water_profile = relationship(
        "WaterProfiles", foreign_keys=[target_water_profile_id]
    )
    fermentation_profile = relationship("FermentationProfiles")
    batch_log = relationship(
        "BatchLogs",
        back_populates="batch",
        uselist=False,
        cascade="all, delete-orphan",
    )
    workflow_history = relationship(
        "BatchWorkflowHistory",
        back_populates="batch",
        cascade="all, delete-orphan",
        order_by="BatchWorkflowHistory.changed_at.desc()",
    )
    # The batch's own ingredient rows, in the order they were written (#604).
    #
    # Without an ``order_by`` Postgres hands them back in heap order, and an
    # UPDATE moves the rewritten row to the end of the heap. Nothing updated
    # these rows until the planning card began saving amounts; then the hop a
    # brewer had just changed traded places with the one below it on the next
    # load. ``Recipes`` orders its four collections by id for the same reason.
    inventory_fermentables = relationship(
        "InventoryFermentable",
        back_populates="batch",
        cascade="all, delete-orphan",
        order_by="InventoryFermentable.id",
    )
    inventory_hops = relationship(
        "InventoryHop",
        back_populates="batch",
        cascade="all, delete-orphan",
        order_by="InventoryHop.id",
    )
    inventory_miscs = relationship(
        "InventoryMisc",
        back_populates="batch",
        cascade="all, delete-orphan",
        order_by="InventoryMisc.id",
    )
    inventory_yeasts = relationship(
        "InventoryYeast",
        back_populates="batch",
        cascade="all, delete-orphan",
        order_by="InventoryYeast.id",
    )
    fermentation_readings = relationship(
        "FermentationReadings",
        back_populates="batch",
        cascade="all, delete-orphan",
        order_by="FermentationReadings.timestamp",
    )
    # Notes on the fermentation timeline (``0076``): the brewer's, and the ones
    # HoppyBrew writes itself (pitch, plan steps, hidden readings, status).
    annotations = relationship(
        "BatchAnnotation",
        back_populates="batch",
        cascade="all, delete-orphan",
        order_by="BatchAnnotation.starts_at",
    )
    # The process steps recorded as done (``0100``): a cider's must prepared,
    # treated and pitched. See ``modules/batch_steps.py``.
    steps = relationship(
        "BatchStep",
        back_populates="batch",
        cascade="all, delete-orphan",
        order_by="BatchStep.done_at, BatchStep.id",
    )
    # The dated tastings (``0105``). Read them through ``tasting_service``,
    # which knows which one is the latest.
    tastings = relationship(
        "Tasting", back_populates="batch", cascade="all, delete-orphan"
    )
    # The kegs the batch was packaged into (``0101``), in the order listed.
    # None for a batch whose record is one total; see ``BatchKeg``.
    kegs = relationship(
        "BatchKeg",
        back_populates="batch",
        cascade="all, delete-orphan",
        order_by="BatchKeg.position, BatchKeg.id",
    )
    batch_ingredients = relationship(
        "BatchIngredient",
        back_populates="batch",
        cascade="all, delete-orphan",
    )
