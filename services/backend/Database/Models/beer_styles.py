from sqlalchemy import (
    CheckConstraint,
    Column,
    Integer,
    String,
    ForeignKey,
    Boolean,
    Text,
    Numeric,
    Index,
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


class StyleCategory(Base):
    """
    Represents hierarchical beer style categories

    Relationships:
    - ONE category can have MANY sub-categories (self-referential)
    - ONE category can have MANY beer styles
    - ONE category belongs to ONE guideline source
    """

    __tablename__ = "style_categories"

    id = Column(Integer, primary_key=True, autoincrement=True)
    guideline_source_id = Column(
        Integer, ForeignKey("style_guideline_sources.id"), nullable=False
    )
    name = Column(String(255), nullable=False)
    code = Column(String(20), nullable=True)  # e.g., "1", "21", etc.
    description = Column(Text, nullable=True)
    parent_category_id = Column(
        Integer, ForeignKey("style_categories.id"), nullable=True
    )

    # Relationships
    guideline_source = relationship("StyleGuidelineSource", back_populates="categories")
    parent_category = relationship(
        "StyleCategory", remote_side=[id], backref="subcategories"
    )
    beer_styles = relationship("BeerStyle", back_populates="category")

    __table_args__ = (
        Index("idx_category_guideline", "guideline_source_id"),
        Index("idx_category_parent", "parent_category_id"),
        Index("idx_category_code", "code"),
    )


class BeerStyle(Base):
    """
    Comprehensive beer style information based on BJCP and other guidelines

    Relationships:
    - ONE style belongs to ONE guideline source
    - ONE style belongs to ONE category
    - ONE style can be associated with MANY recipes
    """

    __tablename__ = "beer_styles"

    id = Column(Integer, primary_key=True, autoincrement=True)
    guideline_source_id = Column(
        Integer, ForeignKey("style_guideline_sources.id"), nullable=True
    )
    category_id = Column(Integer, ForeignKey("style_categories.id"), nullable=True)

    # Basic Information
    name = Column(String(255), nullable=False)
    # Which drink the style describes (``Database.enums.BEVERAGE_TYPES``):
    # the style picker and the matcher only offer a recipe the styles of its
    # own type. The table keeps its name; most of its rows are beer.
    beverage_type = Column(
        String(BEVERAGE_TYPE_LENGTH),
        nullable=False,
        default=DEFAULT_BEVERAGE_TYPE,
        server_default=DEFAULT_BEVERAGE_TYPE,
    )
    style_code = Column(String(20), nullable=True)  # e.g., "21A"
    subcategory = Column(String(100), nullable=True)

    # Basic Parameters with proper numeric types
    abv_min = Column(Numeric(4, 2), nullable=True)
    abv_max = Column(Numeric(4, 2), nullable=True)
    og_min = Column(Numeric(5, 3), nullable=True)
    og_max = Column(Numeric(5, 3), nullable=True)
    fg_min = Column(Numeric(5, 3), nullable=True)
    fg_max = Column(Numeric(5, 3), nullable=True)
    # NUMERIC since 0085_style_ibu_numeric (#550): a range like 7.5-12 was
    # stored as 7-12.
    ibu_min = Column(Numeric(6, 2), nullable=True)
    ibu_max = Column(Numeric(6, 2), nullable=True)
    color_min_ebc = Column(Numeric(6, 2), nullable=True)
    color_max_ebc = Column(Numeric(6, 2), nullable=True)
    color_min_srm = Column(Numeric(6, 2), nullable=True)
    color_max_srm = Column(Numeric(6, 2), nullable=True)

    # Detailed Descriptions
    description = Column(Text, nullable=True)
    aroma = Column(Text, nullable=True)
    appearance = Column(Text, nullable=True)
    flavor = Column(Text, nullable=True)
    mouthfeel = Column(Text, nullable=True)
    overall_impression = Column(Text, nullable=True)
    comments = Column(Text, nullable=True)
    history = Column(Text, nullable=True)
    ingredients = Column(Text, nullable=True)
    comparison = Column(Text, nullable=True)
    examples = Column(Text, nullable=True)  # Comma-separated commercial examples

    # Metadata
    is_custom = Column(Boolean, default=False)
    # There is deliberately no "who made this" column here. ``created_by`` was
    # an unconstrained INTEGER reserved for a future user reference that
    # nothing ever wrote, and that nothing read beyond passing its NULL along;
    # ``0081_recipe_audit_cols`` dropped it (#446).
    # If styles ever get an owner, it is an ``owner_id`` FK like
    # ``Recipes.owner_id``. Who *checked* a style is ``verified_by`` below.
    created_at = Column(UTCDateTime(), server_default=func.now())
    updated_at = Column(
        UTCDateTime(), server_default=func.now(), onupdate=func.now()
    )

    # Provenance + fact-check metadata (issue #45)
    source_url = Column(String(1000), nullable=True)
    # draft | verified | disputed
    fact_check_status = Column(String(20), nullable=False, server_default="draft")
    fact_check_notes = Column(Text, nullable=True)
    verified_by = Column(String(255), nullable=True)
    verified_at = Column(UTCDateTime(), nullable=True)

    # Relationships
    guideline_source = relationship(
        "StyleGuidelineSource", back_populates="beer_styles"
    )
    category = relationship("StyleCategory", back_populates="beer_styles")

    __table_args__ = (
        CheckConstraint(
            in_list("beverage_type", BEVERAGE_TYPES),
            name="ck_beer_styles_beverage_type",
        ),
        Index("idx_beer_style_name", "name"),
        Index("idx_beer_style_code", "style_code"),
        Index("idx_beer_style_guideline", "guideline_source_id"),
        Index("idx_beer_style_category", "category_id"),
        Index("idx_beer_style_custom", "is_custom"),
        Index("idx_beer_style_abv", "abv_min", "abv_max"),
        Index("idx_beer_style_ibu", "ibu_min", "ibu_max"),
    )
