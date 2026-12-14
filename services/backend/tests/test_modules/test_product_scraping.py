"""Unit tests for the HTML product-scraping service (issue #4)."""

from decimal import Decimal

from bs4 import BeautifulSoup

from modules.product_scraping import (
    infer_package_from_text,
    extract_meta_content,
    extract_description,
    is_bad_image_url,
    normalize_url,
    image_url_score,
    extract_best_image,
)


def test_infer_package_from_text():
    assert infer_package_from_text("Eclipse 100g") == ("100", "g", Decimal("100"))
    assert infer_package_from_text("1 kg") == ("1", "kg", Decimal("1"))
    assert infer_package_from_text("7 ml") == ("7", "ml", Decimal("7"))
    # unit normalisation (piece -> pcs)
    assert infer_package_from_text("2 piece")[1] == "pcs"
    # decimal comma
    assert infer_package_from_text("0,5 l") == ("0.5", "l", Decimal("0.5"))
    assert infer_package_from_text("no size here") == (None, None, None)
    assert infer_package_from_text("") == (None, None, None)


def test_extract_meta_content():
    soup = BeautifulSoup(
        '<meta property="og:image" content="http://x/i.jpg">'
        '<meta name="description" content="A nice hop">',
        "html.parser",
    )
    assert extract_meta_content(soup, prop="og:image") == "http://x/i.jpg"
    assert extract_meta_content(soup, name="description") == "A nice hop"
    assert extract_meta_content(soup, prop="og:title") is None


def test_extract_description_prefers_meta_then_selectors():
    soup = BeautifulSoup(
        '<div class="product-description">'
        'This is a sufficiently long product description.</div>',
        "html.parser",
    )
    assert "sufficiently long" in extract_description(soup)
    assert extract_description(BeautifulSoup("<div></div>", "html.parser")) is None


def test_is_bad_image_url():
    assert is_bad_image_url(None) is True
    assert is_bad_image_url("data:image/png;base64,abc") is True
    assert is_bad_image_url("http://x/logo.svg") is True
    assert is_bad_image_url("http://x/woocommerce-placeholder.png") is True
    assert is_bad_image_url("http://x/product.jpg") is False


def test_normalize_url():
    assert normalize_url("//cdn.x/i.jpg", "https://shop.example") == "https://cdn.x/i.jpg"
    assert normalize_url("/img/i.jpg", "https://shop.example") == "https://shop.example/img/i.jpg"
    assert normalize_url("https://x/i.jpg", "https://shop.example") == "https://x/i.jpg"
    assert normalize_url("data:image/png;base64,abc", "https://shop.example") is None
    assert normalize_url(None, "https://shop.example") is None


def test_image_url_score_prefers_product_images():
    product = image_url_score("https://cdn.x/wp-content/uploads/product.jpg")
    logo = image_url_score("https://x/logo.svg")
    assert product > logo


def test_extract_best_image_picks_highest_scoring():
    soup = BeautifulSoup(
        '<meta property="og:image" content="/logo.svg">'
        '<img class="wp-post-image" src="/wp-content/uploads/product.jpg">',
        "html.parser",
    )
    best = extract_best_image(soup, "https://shop.example")
    assert best == "https://shop.example/wp-content/uploads/product.jpg"
