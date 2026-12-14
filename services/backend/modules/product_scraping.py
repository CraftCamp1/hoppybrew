"""HTML product-scraping helpers (service layer, issue #4).

Pure parsing/normalisation logic for extracting product metadata (package
size, description, best image) from a retailer page's HTML, factored out of
``api/endpoints/supplier_products.py`` so the router stays thin and this logic
is unit-testable without HTTP. See ``docs/architecture/service-layer.md``.

These functions take strings / ``BeautifulSoup`` objects and return values —
no network access, no database.
"""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Optional
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup


def infer_package_from_text(
    text: str,
) -> tuple[Optional[str], Optional[str], Optional[Decimal]]:
    """Best-effort parse of package size/unit from a product name or free text.

    Examples: ``"Eclipse 100g"`` -> ``("100", "g", 100)``;
              ``"1 kg"`` -> ``("1", "kg", 1)``; ``"7 ml"`` -> ``("7", "ml", 7)``.
    Returns ``(value_str, unit, value_decimal)`` or ``(None, None, None)``.
    """
    if not text:
        return None, None, None

    m = re.search(
        r"(\d+(?:[.,]\d+)?)\s*(kg|g|ml|l|oz|lb|pcs|pc|piece|pkg|pack)\b",
        text,
        re.IGNORECASE,
    )
    if not m:
        return None, None, None

    value_raw = m.group(1).replace(",", ".")
    unit_raw = m.group(2).lower()
    unit_map = {
        "pc": "pcs",
        "piece": "pcs",
        "pack": "pkg",
    }
    unit = unit_map.get(unit_raw, unit_raw)

    try:
        value = Decimal(value_raw)
    except Exception:
        return None, None, None

    return value_raw, unit, value


def extract_meta_content(
    soup: BeautifulSoup, *, prop: str | None = None, name: str | None = None
) -> Optional[str]:
    if prop:
        tag = soup.find("meta", attrs={"property": prop})
        if tag and tag.get("content"):
            return str(tag.get("content")).strip()
    if name:
        tag = soup.find("meta", attrs={"name": name})
        if tag and tag.get("content"):
            return str(tag.get("content")).strip()
    return None


def extract_description(soup: BeautifulSoup) -> Optional[str]:
    meta = extract_meta_content(soup, name="description")
    if meta:
        return meta

    selectors = [
        ".woocommerce-product-details__short-description",
        ".woocommerce-Tabs-panel--description",
        "#tab-description",
        ".product-description",
        ".description",
    ]
    for sel in selectors:
        el = soup.select_one(sel)
        if not el:
            continue
        text = " ".join(el.get_text(" ", strip=True).split())
        if len(text) >= 20:
            return text
    return None


def is_bad_image_url(url: Optional[str]) -> bool:
    if not url:
        return True
    u = str(url).strip()
    if not u:
        return True
    lower = u.lower()
    if lower.startswith("data:") or "data:image" in lower:
        return True
    if lower.endswith(".svg"):
        return True
    if "woocommerce-placeholder" in lower:
        return True
    return False


def normalize_url(candidate: Optional[str], base_url: str) -> Optional[str]:
    if not candidate:
        return None
    c = str(candidate).strip()
    if not c:
        return None
    lower = c.lower()
    if lower.startswith("data:") or "data:image" in lower:
        return None
    if c.startswith("//"):
        base = urlparse(base_url)
        scheme = base.scheme or "https"
        return f"{scheme}:{c}"
    if lower.startswith("http://") or lower.startswith("https://"):
        return c
    return urljoin(base_url, c)


def image_url_score(url: Optional[str]) -> int:
    if not url:
        return 0
    u = str(url).strip()
    if not u:
        return 0
    lower = u.lower()
    if "data:image" in lower:
        return -100

    score = 0
    if any(k in lower for k in ["logo", "favicon", "sprite", "icon"]):
        score -= 30
    if "placeholder" in lower:
        score -= 40
    if lower.endswith(".svg"):
        score -= 50
    if any(
        k in lower
        for k in ["user/shop/big", "wp-content/uploads", "/uploads/", "product"]
    ):
        score += 25
    if "cdn." in lower:
        score += 10
    return score


def extract_best_image(soup: BeautifulSoup, base_url: str) -> Optional[str]:
    candidates: list[str] = []

    # Social/meta images
    for meta in [
        extract_meta_content(soup, prop="og:image:secure_url"),
        extract_meta_content(soup, prop="og:image"),
        extract_meta_content(soup, name="twitter:image"),
    ]:
        if meta:
            candidates.append(meta)

    link_image = soup.find("link", attrs={"rel": "image_src"})
    if link_image and link_image.get("href"):
        candidates.append(str(link_image.get("href")))

    # Common ecommerce product image locations (WooCommerce + Shoptet/others)
    selectors = [
        ".woocommerce-product-gallery__wrapper img",
        ".woocommerce-product-gallery img",
        "img.wp-post-image",
        "img.attachment-woocommerce_single",
        "img.attachment-shop_single",
        "img.product-image",
        "img[data-large_image]",
    ]

    for sel in selectors:
        for img in soup.select(sel):
            for attr in ["data-large_image", "data-src", "data-lazy-src", "src"]:
                val = img.get(attr)
                if val:
                    candidates.append(str(val))
                    break
            srcset = img.get("srcset")
            if srcset:
                first = str(srcset).split(",")[0].strip().split(" ")[0].strip()
                if first:
                    candidates.append(first)

    normalized: list[str] = []
    seen = set()
    for c in candidates:
        n = normalize_url(c, base_url)
        if not n:
            continue
        if n in seen:
            continue
        seen.add(n)
        normalized.append(n)

    if not normalized:
        return None

    normalized.sort(key=image_url_score, reverse=True)
    return normalized[0]
