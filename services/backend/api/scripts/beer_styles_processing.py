# scripts/beer_styles_processing.py

from bs4 import BeautifulSoup
import requests
from sqlalchemy.exc import IntegrityError
from database import get_session_local
from Database.Models import StyleGuidelines
from logger_config import get_logger

# Get logger instance

logger = get_logger("WebScraper")

# One line on purpose: the old triple-quoted literal carried an embedded
# newline + indentation and only worked because the site redirected (#304).
BA_STYLES_URL = (
    "https://www.brewersassociation.org/resources/"
    "brewers-association-beer-style-guidelines/"
)


def scrape_and_process_beer_styles(html: str | None = None):
    """Scrape the BA page into the legacy ``style_guidelines`` table.

    Nothing in the app reads that table; ``beer_styles`` is what the Beer
    Styles page shows, and ``Services.style_scrapers`` is what fills it
    (#438). This is kept so the 168 rows here keep being maintained, and
    takes ``html`` so the refresh can hand over the page it already fetched
    instead of asking the site twice.
    """
    if html is None:
        logger.info("Scraping data from Brewers Association website")
        html = requests.get(BA_STYLES_URL, timeout=30).text
    soup = BeautifulSoup(html, "html.parser")
    beer_styles_section = soup.find("section", id="beer-styles")
    beer_style_groups = beer_styles_section.findAll("div", class_="beer-style-group")
    styles_data = []
    for beer_style_group in beer_style_groups:
        block_heading = "Unknown"
        circle_image = None
        for element in beer_style_group.children:
            if element.name == "h2" and "origin" in element.get("class", []):
                origin_heading = element
                block_heading = origin_heading.text.strip()
                circle_image = (
                    origin_heading.find("img")["src"]
                    if origin_heading.find("img")
                    else None
                )
            elif element.name == "div" and "beer-style" in element.get("class", []):
                style_data = parse_beer_style(element)
                if style_data:
                    style_data["block_heading"] = block_heading
                    style_data["circle_image"] = circle_image
                    styles_data.append(style_data)
    if styles_data:
        logger.info("Storing data in the database")
        store_in_db(styles_data)
    else:
        logger.warning("No data to store")


def parse_beer_style(beer_style):
    style_data = {}
    # Extract the name of the beer style

    style_name_tag = beer_style.find("li")
    if style_name_tag:
        style_data["category"] = style_name_tag.text.strip()
    # Extract other attributes

    details = beer_style.findAll("li")
    for detail in details[1:]:  # Skip the first item since it's the name
        strong_tag = detail.find("strong")
        if strong_tag:
            key = strong_tag.text.strip().replace(":", "").replace(" ", "_").lower()
            value = strong_tag.next_sibling.strip() if strong_tag.next_sibling else ""
            style_data[key] = value
    # Extract horizontal details

    horizontal_details = beer_style.find("ul", class_="horizontal wider")
    if horizontal_details:
        horizontal_items = horizontal_details.findAll("li")
        for item in horizontal_items:
            strong_tag = item.find("strong")
            if strong_tag:
                key = strong_tag.text.strip().replace(":", "").replace(" ", "_").lower()
                value = (
                    strong_tag.next_sibling.strip() if strong_tag.next_sibling else ""
                )
                style_data[key] = value
    return style_data


def _style_fields(style):
    """Map one scraped style dict onto StyleGuidelines column values."""
    return {
        "color": style.get("color"),
        "clarity": style.get("clarity"),
        "perceived_malt_and_aroma": style.get("perceived_malt_aroma_&_flavor"),
        "perceived_hop_and_aroma": style.get("perceived_hop_aroma_&_flavor"),
        "perceived_bitterness": style.get("perceived_bitterness"),
        "fermentation_characteristics": style.get("fermentation_characteristics"),
        "body": style.get("body"),
        "additional_notes": style.get("additional_notes"),
        "og": style.get("original_gravity_(°plato)"),
        "fg": style.get("apparent_extract/final_gravity_(°plato)"),
        "abv": style.get("alcohol_by_weight_(volume)"),
        "ibu": style.get("bitterness_(ibu)"),
        "ebc": style.get("color_srm_(ebc)"),
        "block_heading": style.get("block_heading"),
        "circle_image": style.get("circle_image"),
    }


def store_in_db(styles_data):
    """Upsert scraped styles into ``style_guidelines``, keyed on ``category`` (#304).

    Re-running the refresh updates the existing rows instead of appending the
    whole set again. Only the scraped (recipe-less) rows are matched; if older
    duplicates exist, the lowest id is updated and the rest are left alone.

    Returns ``{"inserted": n, "updated": m}``.
    """
    session = get_session_local()()
    inserted = updated = 0
    try:
        existing = {}
        rows = (
            session.query(StyleGuidelines)
            .filter(StyleGuidelines.recipe_id.is_(None))
            .order_by(StyleGuidelines.id)
            .all()
        )
        for row in rows:
            existing.setdefault(row.category, row)

        for style in styles_data:
            category = style.get("category")
            if not category:
                continue
            fields = _style_fields(style)
            row = existing.get(category)
            if row is None:
                row = StyleGuidelines(category=category, **fields)
                session.add(row)
                existing[category] = row
                inserted += 1
            else:
                for key, value in fields.items():
                    setattr(row, key, value)
                updated += 1
        session.commit()
    except IntegrityError:
        session.rollback()
        logger.exception("IntegrityError while storing beer styles")
        raise
    finally:
        session.close()
    return {"inserted": inserted, "updated": updated}


def main():
    logger.info("WebScraper: Starting the process")
    scrape_and_process_beer_styles()
    logger.info("WebScraper: Process completed")
