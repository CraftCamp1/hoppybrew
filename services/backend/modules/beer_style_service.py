"""Beer style service layer (#305, second slice).

Style guideline sources, style categories and beer styles: reading, searching,
suggesting and scoring styles against a recipe's vitals, editing custom styles,
the fact-check status, and the bulk import of scraped guideline data.
Extracted from ``api/endpoints/beer_styles.py``, which now only parses
requests, calls in here and maps the errors below to HTTP (the "thin routers +
service layer" pattern; see ``docs/architecture/service-layer.md``). The
per-style scoring maths stays in ``modules/style_matching.py``.

Functions take an explicit ``Session`` and import nothing from FastAPI. A
refusal is one of the small exception classes below; its ``detail`` is the
text the endpoint has always answered with. Every refusal is raised before
anything is written. A failing commit propagates unchanged, for the router to
roll back and answer as before.
"""

from __future__ import annotations

from typing import List, Optional

from sqlalchemy import and_, or_
from sqlalchemy.orm import Query, Session, joinedload

import Database.Models as models
import Database.Schemas as schemas
from Database.timestamps import utc_now
from modules.beverage_types import style_beverage_type
from modules.colour import ebc_to_srm
from Services.style_scrapers.mapping import beer_style_fields
from Services.style_scrapers.models import ScrapedStyle, StyleRange
from Services.style_scrapers.upsert import apply_fields, match_key
# Style scoring logic lives in the service layer (issue #4); aliased to the
# historical private names used below.
from modules.style_matching import (
    STYLE_PARAM_TYPICAL_WIDTH as _STYLE_PARAM_TYPICAL_WIDTH,
    DISTINCTIVE_SIGNALS as _DISTINCTIVE_SIGNALS,
    score_style as _score_style,
    srm_bound as _srm_bound,
    calculate_centrality_score as _calculate_centrality_score,
    param_specificity as _param_specificity,
    confidence_and_rating as _confidence_and_rating,
    rating_for_confidence as _rating_for_confidence,
    detect_style_character as _detect_style_character,
    character_adjustment as _character_adjustment,
    classify_fermentation_family as _classify_fermentation_family,
    family_adjustment as _family_adjustment,
)


class BeerStyleError(Exception):
    """A request the beer style service refuses; ``detail`` is the message."""

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class GuidelineSourceNotFound(BeerStyleError):
    def __init__(self, detail: str = "Style guideline source not found"):
        super().__init__(detail)


class StyleCategoryNotFound(BeerStyleError):
    def __init__(self):
        super().__init__("Style category not found")


class BeerStyleNotFound(BeerStyleError):
    def __init__(self):
        super().__init__("Beer style not found")


class StandardStyleReadOnly(BeerStyleError):
    """A standard (non-custom) style may not be edited or deleted."""


class InvalidFactCheckStatus(BeerStyleError):
    """The fact-check status is not one of ``FACT_CHECK_STATUSES``."""


class CustomFlagReadOnly(BeerStyleError):
    """An update tried to change ``is_custom`` (#536).

    Flipping a custom style to standard would lock it: standard styles refuse
    every edit and delete. The style editor sends the style back as it read
    it, so the current value is accepted and only a change is refused.
    """

    def __init__(self):
        super().__init__(
            "is_custom cannot be changed: a custom style stays custom. "
            "Leave it out, or send its current value."
        )


FACT_CHECK_STATUSES = {"draft", "verified", "disputed"}


# ============================================================================
# Style guideline sources
# ============================================================================


def guideline_source_query(db: Session, is_active: Optional[bool] = None) -> Query:
    """Style guideline sources, optionally filtered by active status (unpaginated)."""
    query = db.query(models.StyleGuidelineSource)
    if is_active is not None:
        query = query.filter(
            models.StyleGuidelineSource.is_active == is_active)
    return query


def get_guideline_source(db: Session, source_id: int) -> models.StyleGuidelineSource:
    """The source, or ``GuidelineSourceNotFound``."""
    source = (
        db.query(models.StyleGuidelineSource)
        .filter(models.StyleGuidelineSource.id == source_id)
        .first()
    )
    if not source:
        raise GuidelineSourceNotFound()
    return source


def create_guideline_source(
    db: Session, source: schemas.StyleGuidelineSourceCreate
) -> models.StyleGuidelineSource:
    """Create a new style guideline source."""
    db_source = models.StyleGuidelineSource(**source.model_dump())
    db.add(db_source)
    db.commit()
    db.refresh(db_source)
    return db_source


def update_guideline_source(
    db: Session, source_id: int, source: schemas.StyleGuidelineSourceUpdate
) -> models.StyleGuidelineSource:
    """Update an existing style guideline source."""
    db_source = get_guideline_source(db, source_id)

    # Only update fields that are provided in the request
    update_data = source.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        if hasattr(db_source, key):
            setattr(db_source, key, value)

    db.commit()
    db.refresh(db_source)
    return db_source


def delete_guideline_source(db: Session, source_id: int) -> None:
    """Delete a style guideline source."""
    db_source = get_guideline_source(db, source_id)

    db.delete(db_source)
    db.commit()


# ============================================================================
# Style suggestions and matching
# ============================================================================


def suggest_styles(
    db: Session,
    *,
    og: Optional[float] = None,
    fg: Optional[float] = None,
    abv: Optional[float] = None,
    ibu: Optional[float] = None,
    srm: Optional[float] = None,
    guideline_source_id: Optional[int] = None,
    beverage_type: Optional[str] = None,
    limit: int = 10,
) -> List[schemas.BeerStyleMatch]:
    """
    Return the closest beer styles based on provided vitals.
    Lower score = closer match. Any subset of vitals may be provided.
    """
    query = db.query(models.BeerStyle)
    if beverage_type is not None:
        query = query.filter(models.BeerStyle.beverage_type == beverage_type)
    if guideline_source_id is not None:
        query = query.filter(
            models.BeerStyle.guideline_source_id == guideline_source_id
        )
    styles = query.all()

    scored = []
    for style in styles:
        score, matched_fields = _score_style(
            style, og=og, fg=fg, abv=abv, ibu=ibu, srm=srm
        )
        if score != float("inf"):
            scored.append((score, matched_fields, style))

    scored.sort(key=lambda t: t[0])
    results = []
    for score, matched_fields, style in scored[: max(limit, 1)]:
        results.append(
            schemas.BeerStyleMatch(
                style=style,
                score=round(score, 3),
                matched_fields=matched_fields,
            )
        )
    return results


def _float_or_none(value) -> Optional[float]:
    """``float(value)``, keeping ``None`` as ``None`` -- and 0 as 0.0 (#536)."""
    return float(value) if value is not None else None


def detailed_style_matches(
    db: Session,
    *,
    og: Optional[float] = None,
    fg: Optional[float] = None,
    abv: Optional[float] = None,
    ibu: Optional[float] = None,
    ebc: Optional[float] = None,
    srm: Optional[float] = None,
    guideline_source_id: Optional[int] = None,
    style_id: Optional[int] = None,
    declared_style_id: Optional[int] = None,
    character_signals: Optional[str] = None,
    beverage_type: Optional[str] = None,
    limit: int = 10,
) -> List[dict]:
    """
    Calculate detailed match percentages for recipe parameters against beer styles.

    This endpoint is used to:
    1. Match a recipe to recognized beer styles with percentage scores
    2. Identify which parameters are in/out of style guidelines
    3. Help brewers adjust recipes to better match a target style

    Returns overall_match (0-100%) and per-parameter breakdown:
    - og, fg, abv, ibu, color each with score, in_range, and deviation

    The scoring uses factual data from BJCP/BA style guidelines as the
    source of truth for what a style "should" be.
    """
    # Convert EBC to SRM if provided
    color_srm = srm
    if ebc is not None and srm is None:
        color_srm = ebc_to_srm(ebc)

    query = db.query(models.BeerStyle)
    if beverage_type is not None:
        # A recipe is matched against the styles of its own drink only.
        query = query.filter(models.BeerStyle.beverage_type == beverage_type)
    if guideline_source_id is not None:
        query = query.filter(
            models.BeerStyle.guideline_source_id == guideline_source_id)
    if style_id is not None:
        query = query.filter(models.BeerStyle.id == style_id)

    # Distinctive character traits detected in the recipe's ingredients. Kept to
    # the known signals so junk input can't inject noise; empty => no adjustment.
    recipe_signals = {
        s.strip().lower()
        for s in (character_signals or "").split(",")
        if s.strip().lower() in _DISTINCTIVE_SIGNALS
    }

    # The recipe's fermentation family (ale/lager), inferred from its declared
    # style's name. Used to demote cross-family candidates (e.g. an India Pale
    # Lager for an IPA recipe) — a distinction the numeric vitals can't see.
    recipe_family = None
    if declared_style_id is not None:
        _declared = db.query(models.BeerStyle).filter(
            models.BeerStyle.id == declared_style_id
        ).first()
        if _declared is not None:
            recipe_family = _classify_fermentation_family(_declared.name)

    styles = query.all()
    results = []

    for style in styles:
        # Per-parameter match by centrality within the style range: values near
        # the middle score ~100, decaying toward/past the edges. This replaces a
        # flat 100% for anything in-range, so a beer that merely fits several
        # broad, overlapping styles no longer ties at 100% against all of them.
        og_score, og_in_range, og_dev = _calculate_centrality_score(
            og, style.og_min, style.og_max
        )
        fg_score, fg_in_range, fg_dev = _calculate_centrality_score(
            fg, style.fg_min, style.fg_max
        )
        abv_score, abv_in_range, abv_dev = _calculate_centrality_score(
            abv, style.abv_min, style.abv_max
        )
        ibu_score, ibu_in_range, ibu_dev = _calculate_centrality_score(
            ibu, style.ibu_min, style.ibu_max
        )

        # Color - prefer SRM values if available
        # (a bound of 0 is a bound: ``is not None``, not truthiness, #536)
        color_min = _srm_bound(style.color_min_srm, style.color_min_ebc)
        color_max = _srm_bound(style.color_max_srm, style.color_max_ebc)
        color_score, color_in_range, color_dev = _calculate_centrality_score(
            color_srm, color_min, color_max
        )

        # Weighted overall score. Colour and IBU are the most discriminating
        # vitals between styles, so they carry a touch more weight.
        weights = {"og": 1.0, "fg": 1.0, "ibu": 1.5, "color": 1.3, "abv": 1.0}
        scores = {
            "og": og_score,
            "fg": fg_score,
            "ibu": ibu_score,
            "color": color_score,
            "abv": abv_score,
        }

        total_weight = 0.0
        weighted_sum = 0.0
        for param, score in scores.items():
            if score is not None:
                total_weight += weights[param]
                weighted_sum += score * weights[param]

        overall_match = round(weighted_sum / total_weight,
                              1) if total_weight > 0 else 0.0

        # Check if all provided parameters are in range
        in_range_checks = [og_in_range, fg_in_range,
                           abv_in_range, ibu_in_range, color_in_range]
        all_in_range = all(r for r in in_range_checks if r is not None)

        # Confidence model (issue #47): penalize sparse coverage and broad ranges
        # so unrelated styles can't trivially read as a perfect match.
        ranges = {
            "og": (style.og_min, style.og_max),
            "fg": (style.fg_min, style.fg_max),
            "abv": (style.abv_min, style.abv_max),
            "ibu": (style.ibu_min, style.ibu_max),
            "color": (color_min, color_max),
        }
        specificities = [
            sp
            for param, score in scores.items()
            if score is not None
            for sp in [
                _param_specificity(*ranges[param], _STYLE_PARAM_TYPICAL_WIDTH[param])
            ]
            if sp is not None
        ]
        specificity_score = (
            round(sum(specificities) / len(specificities), 1)
            if specificities
            else 0.0
        )
        num_provided = sum(
            1 for v in (og, fg, abv, ibu, color_srm) if v is not None
        )
        compared_count = sum(1 for s in scores.values() if s is not None)
        coverage_score = (
            round(100.0 * compared_count / num_provided, 1) if num_provided else 0.0
        )
        confidence_score, rating = _confidence_and_rating(
            overall_match, coverage_score, specificity_score, compared_count
        )

        # Character cross-check: traits vitals can't see (sour/roast/smoke).
        # Detected from the style's name + ingredients (its prose is full of
        # negations like "roasted malt absent", so it's deliberately skipped).
        # A contradiction with the recipe's own detected character demotes the
        # style; a match nudges it up. Only acted on when the recipe actually
        # supplied signals — absence of a detected trait is not evidence the beer
        # lacks it (it may just be missing ingredient data), so we make no
        # judgement and report a zero delta.
        style_text = f"{style.name or ''} {style.ingredients or ''}"
        style_character = _detect_style_character(style_text)
        if recipe_signals:
            char_delta, char_reasons = _character_adjustment(
                recipe_signals, style_character
            )
            confidence_score = max(
                0.0, min(100.0, round(confidence_score + char_delta, 1))
            )
            rating = _rating_for_confidence(
                confidence_score, coverage_score, compared_count
            )
        else:
            char_delta, char_reasons = 0.0, []

        # Ale vs lager: the deepest categorical split, invisible to the vitals.
        # Demote a candidate whose fermentation family contradicts the recipe's
        # (both inferred from style names) so an India Pale Lager can't rank as an
        # "excellent match" for an ale. Only fires when both families are known.
        style_family = _classify_fermentation_family(style.name)
        fam_delta, fam_reasons = _family_adjustment(recipe_family, style_family)
        if fam_delta:
            confidence_score = max(
                0.0, min(100.0, round(confidence_score + fam_delta, 1))
            )
            rating = _rating_for_confidence(
                confidence_score, coverage_score, compared_count
            )
            char_reasons = char_reasons + fam_reasons

        results.append({
            "style": {
                "id": style.id,
                "name": style.name,
                "style_code": style.style_code,
                "guideline_source_id": style.guideline_source_id,
                "og_min": _float_or_none(style.og_min),
                "og_max": _float_or_none(style.og_max),
                "fg_min": _float_or_none(style.fg_min),
                "fg_max": _float_or_none(style.fg_max),
                "abv_min": _float_or_none(style.abv_min),
                "abv_max": _float_or_none(style.abv_max),
                "ibu_min": _float_or_none(style.ibu_min),
                "ibu_max": _float_or_none(style.ibu_max),
                "color_min_ebc": _float_or_none(style.color_min_ebc),
                "color_max_ebc": _float_or_none(style.color_max_ebc),
            },
            "overall_match": overall_match,
            "all_in_range": all_in_range,
            "is_declared": declared_style_id is not None and style.id == declared_style_id,
            "coverage_score": coverage_score,
            "specificity_score": specificity_score,
            "confidence_score": confidence_score,
            "rating": rating,
            "character": {
                "recipe": sorted(recipe_signals),
                "style": sorted(style_character),
                "delta": char_delta,
                "reasons": char_reasons,
            },
            "parameters": {
                "og": {"score": og_score, "in_range": og_in_range, "deviation": og_dev},
                "fg": {"score": fg_score, "in_range": fg_in_range, "deviation": fg_dev},
                "abv": {"score": abv_score, "in_range": abv_in_range, "deviation": abv_dev},
                "ibu": {"score": ibu_score, "in_range": ibu_in_range, "deviation": ibu_dev},
                "color": {"score": color_score, "in_range": color_in_range, "deviation": color_dev},
            }
        })

    # Sort by confidence (which folds in coverage + specificity) so the most
    # trustworthy matches lead, not whichever broad style trivially scored 100%.
    results.sort(
        key=lambda x: (x["confidence_score"], x["overall_match"]), reverse=True
    )

    top = results[:limit]
    # Always surface the recipe's declared style, even if its vitals rank it
    # outside the top N — a weak fit to your own declared style is exactly what a
    # brewer wants to see. Appended (not re-ranked) so the honest ordering stands.
    if declared_style_id is not None and not any(r["is_declared"] for r in top):
        declared = next((r for r in results if r["is_declared"]), None)
        if declared is not None:
            top = top + [declared]

    return top


# ============================================================================
# Style categories
# ============================================================================


def category_query(
    db: Session,
    guideline_source_id: Optional[int] = None,
    parent_category_id: Optional[int] = None,
) -> Query:
    """Style categories, optionally filtered by guideline source or parent (unpaginated)."""
    query = db.query(models.StyleCategory)
    if guideline_source_id is not None:
        query = query.filter(
            models.StyleCategory.guideline_source_id == guideline_source_id
        )
    if parent_category_id is not None:
        query = query.filter(
            models.StyleCategory.parent_category_id == parent_category_id
        )
    return query


def get_category(db: Session, category_id: int) -> models.StyleCategory:
    """The category, or ``StyleCategoryNotFound``."""
    category = (
        db.query(models.StyleCategory)
        .filter(models.StyleCategory.id == category_id)
        .first()
    )
    if not category:
        raise StyleCategoryNotFound()
    return category


def create_category(
    db: Session, category: schemas.StyleCategoryCreate
) -> models.StyleCategory:
    """Create a new style category."""
    db_category = models.StyleCategory(**category.model_dump())
    db.add(db_category)
    db.commit()
    db.refresh(db_category)
    return db_category


def update_category(
    db: Session, category_id: int, category: schemas.StyleCategoryUpdate
) -> models.StyleCategory:
    """Update an existing style category."""
    db_category = get_category(db, category_id)

    # Only update fields that are provided and exist on the model
    update_data = category.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        if hasattr(db_category, key):
            setattr(db_category, key, value)

    db.commit()
    db.refresh(db_category)
    return db_category


def delete_category(db: Session, category_id: int) -> None:
    """Delete a style category."""
    db_category = get_category(db, category_id)

    db.delete(db_category)
    db.commit()


# ============================================================================
# Beer styles
# ============================================================================


def list_beer_styles(
    db: Session,
    *,
    guideline_source_id: Optional[int] = None,
    category_id: Optional[int] = None,
    is_custom: Optional[bool] = None,
    beverage_type: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
) -> List[models.BeerStyle]:
    """Get all beer styles with optional filtering."""
    query = db.query(models.BeerStyle).options(
        joinedload(models.BeerStyle.guideline_source),
        joinedload(models.BeerStyle.category),
    )

    if beverage_type is not None:
        query = query.filter(models.BeerStyle.beverage_type == beverage_type)

    if guideline_source_id is not None:
        query = query.filter(
            models.BeerStyle.guideline_source_id == guideline_source_id
        )
    if category_id is not None:
        query = query.filter(models.BeerStyle.category_id == category_id)
    if is_custom is not None:
        query = query.filter(models.BeerStyle.is_custom == is_custom)

    return query.offset(offset).limit(limit).all()


def search_beer_styles(
    db: Session,
    *,
    query: Optional[str] = None,
    guideline_source_id: Optional[int] = None,
    category_id: Optional[int] = None,
    abv_min: Optional[float] = None,
    abv_max: Optional[float] = None,
    ibu_min: Optional[int] = None,
    ibu_max: Optional[int] = None,
    color_min_srm: Optional[float] = None,
    color_max_srm: Optional[float] = None,
    is_custom: Optional[bool] = None,
    limit: int = 100,
    offset: int = 0,
) -> List[models.BeerStyle]:
    """Search beer styles by various criteria."""
    db_query = db.query(models.BeerStyle).options(
        joinedload(models.BeerStyle.guideline_source),
        joinedload(models.BeerStyle.category),
    )

    # Text search
    if query:
        search_filter = or_(
            models.BeerStyle.name.ilike(f"%{query}%"),
            models.BeerStyle.description.ilike(f"%{query}%"),
            models.BeerStyle.examples.ilike(f"%{query}%"),
            models.BeerStyle.style_code.ilike(f"%{query}%"),
        )
        db_query = db_query.filter(search_filter)

    # Guideline source filter
    if guideline_source_id is not None:
        db_query = db_query.filter(
            models.BeerStyle.guideline_source_id == guideline_source_id
        )

    # Category filter
    if category_id is not None:
        db_query = db_query.filter(models.BeerStyle.category_id == category_id)

    # ABV range filter
    if abv_min is not None or abv_max is not None:
        if abv_min is not None and abv_max is not None:
            db_query = db_query.filter(
                and_(
                    models.BeerStyle.abv_max >= abv_min,
                    models.BeerStyle.abv_min <= abv_max,
                )
            )
        elif abv_min is not None:
            db_query = db_query.filter(models.BeerStyle.abv_max >= abv_min)
        elif abv_max is not None:
            db_query = db_query.filter(models.BeerStyle.abv_min <= abv_max)

    # IBU range filter
    if ibu_min is not None or ibu_max is not None:
        if ibu_min is not None and ibu_max is not None:
            db_query = db_query.filter(
                and_(
                    models.BeerStyle.ibu_max >= ibu_min,
                    models.BeerStyle.ibu_min <= ibu_max,
                )
            )
        elif ibu_min is not None:
            db_query = db_query.filter(models.BeerStyle.ibu_max >= ibu_min)
        elif ibu_max is not None:
            db_query = db_query.filter(models.BeerStyle.ibu_min <= ibu_max)

    # Color range filter
    if color_min_srm is not None or color_max_srm is not None:
        if color_min_srm is not None and color_max_srm is not None:
            db_query = db_query.filter(
                and_(
                    models.BeerStyle.color_max_srm >= color_min_srm,
                    models.BeerStyle.color_min_srm <= color_max_srm,
                )
            )
        elif color_min_srm is not None:
            db_query = db_query.filter(
                models.BeerStyle.color_max_srm >= color_min_srm)
        elif color_max_srm is not None:
            db_query = db_query.filter(
                models.BeerStyle.color_min_srm <= color_max_srm)

    # Custom filter
    if is_custom is not None:
        db_query = db_query.filter(models.BeerStyle.is_custom == is_custom)

    return db_query.offset(offset).limit(limit).all()


def get_beer_style(db: Session, style_id: int) -> models.BeerStyle:
    """The style with its source and category loaded, or ``BeerStyleNotFound``."""
    style = (
        db.query(models.BeerStyle)
        .options(
            joinedload(models.BeerStyle.guideline_source),
            joinedload(models.BeerStyle.category),
        )
        .filter(models.BeerStyle.id == style_id)
        .first()
    )

    if not style:
        raise BeerStyleNotFound()
    return style


def _get_style_row(db: Session, style_id: int) -> models.BeerStyle:
    """The bare style row (no eager loads), or ``BeerStyleNotFound``."""
    db_style = (
        db.query(models.BeerStyle).filter(
            models.BeerStyle.id == style_id).first()
    )

    if not db_style:
        raise BeerStyleNotFound()
    return db_style


def create_beer_style(db: Session, style: schemas.BeerStyleCreate) -> models.BeerStyle:
    """Create a new custom beer style."""
    # Force custom flag for user-created styles
    style_data = style.model_dump()
    style_data["is_custom"] = True
    if not style_data.get("beverage_type"):
        # Left out: the column's default (beer), not a NULL.
        style_data.pop("beverage_type", None)

    db_style = models.BeerStyle(**style_data)
    db.add(db_style)
    db.commit()
    db.refresh(db_style)
    return db_style


def update_beer_style(
    db: Session, style_id: int, style: schemas.BeerStyleUpdate
) -> models.BeerStyle:
    """Update an existing beer style. Only custom styles can be updated."""
    db_style = _get_style_row(db, style_id)

    # Only allow updating custom styles
    if not db_style.is_custom:
        raise StandardStyleReadOnly(
            "Cannot modify standard beer styles. Create a custom style instead."
        )

    # Only update fields that are provided and exist on the model
    update_data = style.model_dump(exclude_unset=True)
    # is_custom is read-only here: the current value is accepted (the editor
    # sends the style back as read), a change -- or null -- is refused (#536).
    if "is_custom" in update_data:
        if update_data.pop("is_custom") != db_style.is_custom:
            raise CustomFlagReadOnly()
    for key, value in update_data.items():
        if hasattr(db_style, key):
            setattr(db_style, key, value)

    db.commit()
    db.refresh(db_style)
    return db_style


def set_fact_check_status(
    db: Session, style_id: int, update: schemas.FactCheckUpdate
) -> models.BeerStyle:
    """Mark a style draft/verified/disputed for provenance trust (issue #45)."""
    if update.status not in FACT_CHECK_STATUSES:
        raise InvalidFactCheckStatus(
            f"status must be one of {sorted(FACT_CHECK_STATUSES)}"
        )
    db_style = (
        db.query(models.BeerStyle).filter(models.BeerStyle.id == style_id).first()
    )
    if not db_style:
        raise BeerStyleNotFound()

    db_style.fact_check_status = update.status
    if update.notes is not None:
        db_style.fact_check_notes = update.notes
    if update.status == "verified":
        db_style.verified_by = update.verified_by
        db_style.verified_at = utc_now()
    else:
        # Clearing verification when moving back to draft/disputed.
        db_style.verified_by = None
        db_style.verified_at = None

    db.commit()
    db.refresh(db_style)
    return db_style


def bulk_delete_beer_styles(db: Session, guideline_source_id: int) -> dict:
    """Delete the standard beer styles of a guideline source that nothing uses.

    Two kinds of style are kept and counted instead (#536):

    - custom styles: the single delete is the only way to remove one, and an
      import never touches them either;
    - styles a recipe points at through ``recipes.style_id``: the single
      delete is refused for those by the foreign key (a 409), so the bulk
      delete leaves them and says how many.

    ``message`` and ``deleted_count`` are what the endpoint always answered;
    ``skipped_custom``, ``skipped_in_use`` and their sum ``skipped`` are new.
    """
    source = (
        db.query(models.StyleGuidelineSource)
        .filter(models.StyleGuidelineSource.id == guideline_source_id)
        .first()
    )

    if not source:
        raise GuidelineSourceNotFound("Guideline source not found")

    in_source = db.query(models.BeerStyle.id, models.BeerStyle.is_custom).filter(
        models.BeerStyle.guideline_source_id == guideline_source_id
    ).all()
    custom_ids = {row.id for row in in_source if row.is_custom}
    standard_ids = {row.id for row in in_source if not row.is_custom}
    in_use_ids = set()
    if standard_ids:
        in_use_ids = {
            style_id
            for (style_id,) in db.query(models.Recipes.style_id)
            .filter(models.Recipes.style_id.in_(standard_ids))
            .distinct()
        }
    deletable_ids = standard_ids - in_use_ids

    deleted_count = 0
    if deletable_ids:
        deleted_count = (
            db.query(models.BeerStyle)
            .filter(models.BeerStyle.id.in_(deletable_ids))
            .delete(synchronize_session=False)
        )
    db.commit()

    skipped_custom = len(custom_ids)
    skipped_in_use = len(in_use_ids)
    message = f"Successfully deleted {deleted_count} styles from {source.name}"
    kept = []
    if skipped_custom:
        kept.append(f"{skipped_custom} custom")
    if skipped_in_use:
        kept.append(f"{skipped_in_use} used by recipes")
    if kept:
        message += f"; kept {' and '.join(kept)}"
    return {
        "message": message,
        "deleted_count": deleted_count,
        "skipped": skipped_custom + skipped_in_use,
        "skipped_custom": skipped_custom,
        "skipped_in_use": skipped_in_use,
    }


def delete_beer_style(db: Session, style_id: int) -> None:
    """Delete a beer style. Only custom styles can be deleted."""
    db_style = _get_style_row(db, style_id)

    # Only allow deleting custom styles
    if not db_style.is_custom:
        raise StandardStyleReadOnly("Cannot delete standard beer styles")

    db.delete(db_style)
    db.commit()


# ============================================================================
# Bulk import
# ============================================================================


def import_item_to_scraped_style(
    item: schemas.BeerStyleBulkImportItem,
) -> ScrapedStyle:
    """Read an import item in the vocabulary the guideline pages use."""
    return ScrapedStyle(
        name=item.name,
        source_url=item.url,
        style_code=item.style_code or item.bjcp_id or item.wbc_id,
        category=item.subcategory or item.category,
        origin=item.origin,
        color=item.color_description,
        clarity=item.clarity,
        malt_aroma_flavor=item.malt_aroma_flavor,
        hop_aroma_flavor=item.hop_aroma_flavor,
        apple_aroma_flavor=item.apple_aroma_flavor,
        bitterness=item.bitterness_description,
        tannin=item.tannin,
        fermentation_characteristics=item.fermentation_characteristics,
        body=item.body,
        additional_notes=item.additional_notes,
        overall_impression=item.overall_impression,
        og=StyleRange(item.og_min, item.og_max),
        fg=StyleRange(item.fg_min, item.fg_max),
        abv=StyleRange(item.abv_min, item.abv_max),
        ibu=StyleRange(item.ibu_min, item.ibu_max),
        srm=StyleRange(item.srm_min, item.srm_max),
        ebc=StyleRange(item.ebc_min, item.ebc_max),
    )


def map_import_item_to_beer_style(
    item: schemas.BeerStyleBulkImportItem, source_id: int
) -> dict:
    """Map an import item to BeerStyle column values.

    The field mapping itself lives in ``Services.style_scrapers.mapping`` so
    that an import, the Refresh button and ``tools.refresh_beer_styles`` all
    agree on which column a field belongs in (#438). A BJCP-shaped item that
    names a section outright (``aroma``, ``flavor``, ...) keeps its own text;
    everything else is built from the per-field vocabulary.
    """
    fields = beer_style_fields(import_item_to_scraped_style(item))

    # Sections an item may state directly. These win: the BJCP scrape writes
    # whole sections, the pages write individual fields.
    for column, value in (
        ("overall_impression", item.overall_impression),
        ("appearance", item.appearance),
        ("aroma", item.aroma),
        ("flavor", item.flavor),
        ("mouthfeel", item.mouthfeel),
        ("comments", item.comments),
        ("description", item.description),
    ):
        if value:
            fields[column] = value

    fields.update(
        {
            "history": item.history,
            "ingredients": item.ingredients,
            "comparison": item.style_comparison,
            "examples": item.commercial_examples,
        }
    )
    return {
        "guideline_source_id": source_id,
        "name": item.name,
        "is_custom": False,
        # What the item says it is, else from the heading it came under
        # ("Cider Styles", "Perry").
        "beverage_type": item.beverage_type
        or style_beverage_type(item.subcategory or item.category),
        **fields,
    }


def bulk_import_beer_styles(
    db: Session, request: schemas.BeerStyleBulkImportRequest
) -> schemas.BeerStyleBulkImportResult:
    """
    Import beer styles in bulk from scraped data (JSON format).

    Supports data from:
    - BJCP (Beer Judge Certification Program)
    - Brewers Association
    - World Beer Cup

    The endpoint will:
    1. Create or find the guideline source
    2. Import all styles, updating existing ones by name if found

    Styles are matched on (source, name) and updated in place, so a style's
    id - which recipes point at and which is its URL - never moves. Only the
    fields an item actually carries are written, so importing a file of names
    and numbers cannot blank the text on a style that already has some.
    Custom styles are never overwritten by an import.

    An item that fails to map is skipped and reported in ``errors``; a failing
    commit propagates.
    """
    errors = []
    imported_count = 0
    updated_count = 0
    skipped_count = 0

    # Find or create the guideline source
    source = (
        db.query(models.StyleGuidelineSource)
        .filter(models.StyleGuidelineSource.name == request.source_name)
        .first()
    )

    if not source:
        source = models.StyleGuidelineSource(
            name=request.source_name,
            year=request.source_year,
            abbreviation=request.source_abbreviation,
            description=f"Beer style guidelines from {request.source_name}",
            is_active=True,
        )
        db.add(source)
        db.flush()

    source_id = source.id

    rows = (
        db.query(models.BeerStyle)
        .filter(models.BeerStyle.guideline_source_id == source_id)
        .order_by(models.BeerStyle.id)
        .all()
    )
    by_name = {}
    for row in rows:
        if row.is_custom:
            continue
        by_name.setdefault(match_key(row.name), row)

    # Import each style
    for idx, item in enumerate(request.styles):
        try:
            style_data = map_import_item_to_beer_style(item, source_id)
            key = match_key(item.name)
            existing = by_name.get(key)

            if existing:
                apply_fields(
                    existing,
                    {
                        column: value
                        for column, value in style_data.items()
                        if column not in (
                            "guideline_source_id", "name", "is_custom", "beverage_type",
                        )
                    },
                    replace=False,
                )
                # The drink is the row's own unless the file names one: the
                # category heading is only a guess for a row that is new.
                if item.beverage_type:
                    existing.beverage_type = item.beverage_type
                updated_count += 1
            else:
                new_style = models.BeerStyle(**style_data)
                db.add(new_style)
                by_name[key] = new_style
                imported_count += 1

        except Exception as e:
            errors.append(f"Row {idx + 1} ({item.name}): {str(e)}")
            skipped_count += 1

    db.commit()

    return schemas.BeerStyleBulkImportResult(
        success=True,
        message=f"Successfully processed {imported_count + updated_count} styles",
        source_id=source_id,
        total_submitted=len(request.styles),
        imported_count=imported_count,
        updated_count=updated_count,
        skipped_count=skipped_count,
        errors=errors[:20],  # Limit errors returned
    )
