# services/backend/Database/Models/recipes.py

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from database import Base
from Database.enums import (
    BEVERAGE_TYPE_LENGTH,
    BEVERAGE_TYPES,
    DEFAULT_BEVERAGE_TYPE,
    in_list,
)
from Database.timestamps import UTCDateTime


class Recipes(Base):
    __tablename__ = "recipes"
    __table_args__ = (
        Index("ix_recipes_origin_recipe_id", "origin_recipe_id"),
        Index("ix_recipes_made_from_recipe_id", "made_from_recipe_id"),
        Index("ix_recipes_name_version", "name", "version"),
        CheckConstraint(
            in_list("beverage_type", BEVERAGE_TYPES),
            name="ck_recipes_beverage_type",
        ),
    )
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, index=True)
    is_batch = Column(Boolean, default=False)
    # What the recipe makes: one of ``Database.enums.BEVERAGE_TYPES``
    # (docs/beverage-types.md). Never NULL: every row from before
    # ``0097_beverage_type`` is beer, and so is every row a create path makes
    # without saying otherwise -- both defaults are here so an importer, a
    # seed or hand-run SQL that has never heard of the column still writes a
    # valid row.
    #
    # Fixed once the recipe exists. Its ingredients and its estimates only
    # mean something for the drink they were entered for, so "change this
    # beer into a cider" is a new recipe, not an edit; ``recipe_service``
    # refuses the change. A batch's ``is_batch`` copy carries the same value
    # as the recipe it was copied from.
    #
    # Not the same thing as ``type`` below: that is BeerXML's recipe type
    # ("All Grain", "Extract", ...), which says how a beer is brewed.
    beverage_type = Column(
        String(BEVERAGE_TYPE_LENGTH),
        nullable=False,
        default=DEFAULT_BEVERAGE_TYPE,
        server_default=DEFAULT_BEVERAGE_TYPE,
    )
    origin_recipe_id = Column(Integer, ForeignKey("recipes.id"), nullable=True)
    origin_recipe = relationship(
        "Recipes",
        foreign_keys=[origin_recipe_id],
        remote_side=[id],
        back_populates="derived_recipes",
    )
    derived_recipes = relationship(
        "Recipes",
        foreign_keys=[origin_recipe_id],
        back_populates="origin_recipe",
        # NOT delete-orphan (#314): deleting an origin recipe must never delete
        # its brewed snapshots — they carry batch history. origin_recipe_id is
        # nullable, so an allowed delete disassociates snapshots (SET NULL)
        # rather than destroying them. The delete endpoint also blocks deletion
        # while any batch references the recipe or its snapshots.
        cascade="save-update, merge",
    )
    # The recipe this one was made from with "Make it mine" (``0108``,
    # docs/make-it-mine.md): the original stays as its author wrote it, and
    # this row is the brewer's own version, with other amounts and perhaps
    # other ingredients. Written by ``modules/make_it_mine`` only; it is on no
    # write schema. Not ``origin_recipe_id``: that marks the exact copy a batch
    # was brewed from. Deleting the original leaves the version, without the
    # link.
    made_from_recipe_id = Column(
        Integer, ForeignKey("recipes.id", ondelete="SET NULL"), nullable=True
    )
    made_from = relationship(
        "Recipes",
        foreign_keys=[made_from_recipe_id],
        remote_side=[id],
        back_populates="made_into",
    )
    made_into = relationship(
        "Recipes",
        foreign_keys=[made_from_recipe_id],
        back_populates="made_from",
        cascade="save-update, merge",
    )
    version = Column(Integer)
    type = Column(String)
    brewer = Column(String)
    asst_brewer = Column(String)
    batch_size = Column(Float)
    boil_size = Column(Float)
    boil_time = Column(Integer)
    efficiency = Column(Float)
    notes = Column(String)
    taste_notes = Column(String)
    taste_rating = Column(Integer)
    og = Column(Float)
    fg = Column(Float)
    fermentation_stages = Column(Integer)
    primary_age = Column(Integer)
    primary_temp = Column(Float)
    secondary_age = Column(Integer)
    secondary_temp = Column(Float)
    tertiary_age = Column(Integer)
    age = Column(Integer)
    age_temp = Column(Float)
    carbonation_used = Column(String)
    est_og = Column(Float)
    est_fg = Column(Float)
    est_color = Column(Float)
    # Who wrote ``est_color`` (``modules.colour.COLOUR_SOURCES``); NULL for a
    # row from before 0092_colour_source (#558).
    est_color_source = Column(String(20), nullable=True)
    ibu = Column(Float)
    image_url = Column(String, nullable=True)
    ibu_method = Column(String)
    est_abv = Column(Float)
    abv = Column(Float)
    actual_efficiency = Column(Float)
    calories = Column(Float)
    display_batch_size = Column(String)
    display_boil_size = Column(String)
    display_og = Column(String)
    display_fg = Column(String)
    display_primary_temp = Column(String)
    display_secondary_temp = Column(String)
    display_tertiary_temp = Column(String)
    display_age_temp = Column(String)
    # Who added this recipe to this install (#444). Nullable, and legitimately
    # so: an install running with AUTH_ENABLED off has no logged-in user, and
    # every row that predates this column is unowned until an admin adopts it
    # (``POST /users/{id}/adopt-unowned``).
    #
    # RESTRICT, never CASCADE or SET NULL. Deleting an account must not take
    # the brewing records with it, and must not silently un-own them either --
    # ``delete_user`` refuses with a 409 that names the counts and points at
    # reassignment or Deactivate. The constraint is the backstop for any path
    # that does not go through the endpoint, including hand-run SQL.
    #
    # Not the same thing as ``brewer``: that is the BeerXML "who wrote this
    # recipe" credit (on an imported library it is often the shop or kit the
    # recipe came from), which is about authorship, not about this install's accounts.
    #
    # Not the same thing as ``stock_transactions.created_by`` either (#446):
    # free text naming who or what wrote a ledger row (a process, or a
    # username for a stock count). Not an account; it never joins to ``user``.
    owner_id = Column(
        Integer,
        ForeignKey("user.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    owner = relationship("Users", foreign_keys=[owner_id])

    # Where a recipe copied from the Shared Recipes page came from (``0102``):
    # the credit its licence asks for (name, author, licence, link), a
    # fingerprint of what was copied, and what the published recipe says that
    # this table has no column for (description, tags, mash, water). Written
    # by ``modules/shared_recipes.py``, never by a client: it is on no write
    # schema. NULL for every other recipe.
    #
    # Not ``origin_recipe_id``: that is "the brewed snapshot of", inside this
    # install. Not ``brewer`` either, which the brewer may edit. A clone and a
    # brewed snapshot carry it along: they are still that author's recipe.
    #
    # ``none_as_null``: Python's None is SQL NULL, not the JSON ``null``.
    shared_source = Column(JSON(none_as_null=True), nullable=True)

    # When this row was added to this install, and when it was last edited
    # (#318). ``timestamptz``, stamped by the database's own ``now()``, so the
    # value is an instant and does not depend on the app container's clock
    # zone -- the opposite of ``batches.created_at``, which is naive
    # ``datetime.now``.
    #
    # Both are nullable, and NULL is an answer: "not recorded". The table had
    # no audit columns before ``0081_recipe_audit_cols``, and that migration
    # does not invent a date for a row it cannot date. A row it *could* date
    # (the importer wrote a ``water`` row in the same transaction) carries
    # that moment; every other older row has ``created_at`` NULL for good.
    # ``updated_at`` is NULL on every row from before the migration until the
    # row is next edited.
    #
    # ``created_at`` is "added here", not "written": an imported recipe gets
    # the time of the import, and a clone or a batch's ``is_batch`` copy gets
    # its own (``clone_recipe`` skips both columns on purpose).
    #
    # ``updated_at`` moves when the ORM updates this row. A change to the
    # ingredient rows alone does not touch this row, so the endpoints that
    # make one say so through ``touch_recipe`` in ``modules/recipe_service.py``.
    created_at = Column(UTCDateTime(), nullable=True, server_default=func.now())
    updated_at = Column(
        UTCDateTime(),
        nullable=True,
        server_default=func.now(),
        onupdate=func.now(),
    )

    # Style association (BJCP/BA/etc.)
    style_id = Column(Integer, ForeignKey(
        "beer_styles.id"), nullable=True, index=True)
    style = relationship("BeerStyle")

    @property
    def brewed_batch(self):
        """The batch a brewed snapshot was copied for, or ``None`` (#552).

        Read by ``schemas.Recipe`` so the recipe page can link a snapshot back
        to its batch. Only an ``is_batch`` row loads ``batches``; an ordinary
        recipe answers ``None`` without a query, so recipe lists cost nothing
        extra. A snapshot has one batch by construction; should a restored dump
        hold more, the oldest is the one it was made for.
        """
        if not self.is_batch:
            return None
        return min(self.batches, key=lambda b: b.id, default=None)

    @property
    def style_name(self):
        """Convenience for serializers (e.g. BatchRecipeRef). Defensive against a
        not-loaded relationship so it never raises on a detached instance."""
        try:
            return self.style.name if self.style else None
        except Exception:
            return None
    # The four ingredient collections are ordered by ``id``, which is insertion
    # order and therefore the order the recipe was written in.
    #
    # ``order_by`` here rather than on one query, because every read path has
    # the same problem. Without it the order is whatever Postgres returns, and
    # that is not stable across an UPDATE: a rewritten row moves to the end of
    # the heap (the effect the #403 snapshot note records about pg_dump
    # diffs). Measured while proving #452 against a restored live dump --
    # scaling a triple IPA reordered its 15 hop rows, so
    # its four Azacca and five Mosaic additions came back interleaved
    # differently than they went in.
    #
    # Two things that breaks, and both looked like arithmetic bugs:
    #
    # - A hop schedule a brewer reads top to bottom silently reorders itself
    #   after any edit, so it is no longer the schedule they wrote.
    # - Anything pairing two responses by position -- the scaling sheet's
    #   before/after table is exactly that -- pairs the wrong rows and shows
    #   the scaled weight of the 17 g addition beside the 16 g one.
    hops = relationship(
        "RecipeHop",
        back_populates="recipe",
        cascade="all, delete-orphan",
        order_by="RecipeHop.id",
    )
    fermentables = relationship(
        "RecipeFermentable",
        back_populates="recipe",
        cascade="all, delete-orphan",
        order_by="RecipeFermentable.id",
    )
    yeasts = relationship(
        "RecipeYeast",
        back_populates="recipe",
        cascade="all, delete-orphan",
        order_by="RecipeYeast.id",
    )
    miscs = relationship(
        "RecipeMisc",
        back_populates="recipe",
        cascade="all, delete-orphan",
        order_by="RecipeMisc.id",
    )
    batches = relationship(
        "Batches",
        back_populates="recipe",
        # NOT delete-orphan (#314): a recipe's batches — and every batch log,
        # fermentation reading and workflow row under them — must never be
        # cascade-deleted with the recipe. delete_recipe blocks deletion while
        # batches exist; this is defense-in-depth against any other delete path.
        cascade="save-update, merge",
    )
    style_guideline = relationship(
        "StyleGuidelines",
        back_populates="recipe",
        uselist=False,
        cascade="all, delete-orphan",
    )
    style_profile = relationship(
        "Styles",
        back_populates="recipe",
        uselist=False,
        cascade="all, delete-orphan",
    )
    # Which brewhouse this recipe is written for (#451). A plain reference, not
    # ownership: the profile is a library row shared by every recipe and batch
    # that uses that pot.
    #
    # This used to run the other way round -- `equipment.recipe_id` with
    # `cascade="all, delete-orphan"` -- which forced one copy of the pot per
    # recipe (live grew 40 rows for 5 pots) and put a library table in
    # `recipe_ownership`'s detach list so that deleting a recipe would not take
    # the brewer's equipment with it. Both problems are the same mistake, and
    # inverting the link removes them together.
    #
    # ON DELETE SET NULL, matching `batches.equipment_id`: deleting a pot from
    # the library leaves the recipe, which is still a recipe without one.
    equipment_id = Column(
        Integer, ForeignKey("equipment.id", ondelete="SET NULL"), index=True
    )
    equipment = relationship("EquipmentProfiles", back_populates="recipes")
    water_profiles = relationship(
        "WaterProfiles",
        back_populates="recipe",
        cascade="all, delete-orphan",
    )
    versions = relationship(
        "RecipeVersion",
        back_populates="recipe",
        cascade="all, delete-orphan",
        order_by="RecipeVersion.version_number.desc()",
    )
    attachments = relationship(
        "RecipeAttachment",
        back_populates="recipe",
        cascade="all, delete-orphan",
        order_by="RecipeAttachment.created_at.desc()",
    )
