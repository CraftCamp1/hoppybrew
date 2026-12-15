"""
Scraper Data Validation Service

Validates and normalizes scraped product data before import.
Ensures data quality and consistency across all scrapers.
"""

from logger_config import get_logger
import re
from decimal import Decimal, InvalidOperation
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, field
from enum import Enum
from urllib.parse import urlparse

logger = get_logger(__name__)


class ValidationSeverity(Enum):
    """Severity levels for validation issues."""
    ERROR = "error"       # Data cannot be imported
    WARNING = "warning"   # Data can be imported but needs attention
    INFO = "info"         # Informational note


@dataclass
class ValidationIssue:
    """Represents a single validation issue."""
    field: str
    severity: ValidationSeverity
    message: str
    suggested_fix: Optional[str] = None

    def to_dict(self) -> Dict:
        return {
            "field": self.field,
            "severity": self.severity.value,
            "message": self.message,
            "suggested_fix": self.suggested_fix
        }


@dataclass
class ValidationResult:
    """Result of product validation."""
    is_valid: bool
    product: Dict[str, Any]
    issues: List[ValidationIssue] = field(default_factory=list)

    @property
    def has_errors(self) -> bool:
        return any(i.severity == ValidationSeverity.ERROR for i in self.issues)

    @property
    def has_warnings(self) -> bool:
        return any(i.severity == ValidationSeverity.WARNING for i in self.issues)

    def to_dict(self) -> Dict:
        return {
            "is_valid": self.is_valid,
            "product": self.product,
            "issues": [i.to_dict() for i in self.issues],
            "error_count": sum(1 for i in self.issues if i.severity == ValidationSeverity.ERROR),
            "warning_count": sum(1 for i in self.issues if i.severity == ValidationSeverity.WARNING)
        }


class ScraperDataValidator:
    """
    Validates and normalizes scraped product data.

    Validation rules:
    - Required fields: name, url, category
    - Price must be numeric (not a string with currency symbol)
    - Currency must be valid ISO code
    - URLs must be valid and not placeholder/broken
    - Image URLs must be actual images, not SVG placeholders
    """

    # Valid currency codes
    VALID_CURRENCIES = {
        "EUR", "CZK", "USD", "GBP", "PLN", "HUF", "CHF", "DKK", "SEK", "NOK"
    }

    # Required fields for a valid product
    REQUIRED_FIELDS = ["name", "url", "category"]

    # Fields that should be numeric
    NUMERIC_FIELDS = ["price", "alpha_acid", "stock_quantity"]

    # Patterns that indicate broken/placeholder data
    INVALID_NAME_PATTERNS = [
        r"^add\s+to\s+cart$",
        r"^buy\s+now$",
        r"^click\s+here$",
        r"^\s*$",
    ]

    # SVG placeholder pattern in image URLs
    SVG_PLACEHOLDER_PATTERN = r"data:image/svg\+xml"

    def __init__(self):
        self._invalid_name_regex = re.compile(
            "|".join(self.INVALID_NAME_PATTERNS),
            re.IGNORECASE
        )

    def validate_product(
        self,
        product: Dict[str, Any],
        fix_issues: bool = True
    ) -> ValidationResult:
        """
        Validate a single product dictionary.

        Args:
            product: Product data dictionary
            fix_issues: Whether to attempt auto-fixes

        Returns:
            ValidationResult with validated/fixed product and issues
        """
        issues: List[ValidationIssue] = []
        validated = product.copy()

        # Check required fields
        for field_name in self.REQUIRED_FIELDS:
            if not product.get(field_name):
                issues.append(ValidationIssue(
                    field=field_name,
                    severity=ValidationSeverity.ERROR,
                    message=f"Missing required field: {field_name}"
                ))

        # Validate name
        name = product.get("name", "")
        if name and self._invalid_name_regex.match(name):
            issues.append(ValidationIssue(
                field="name",
                severity=ValidationSeverity.ERROR,
                message=f"Invalid product name: '{name}' (appears to be button text)",
                suggested_fix="Re-scrape with correct name selector"
            ))

        # Validate and fix price
        price_issues = self._validate_price(product, validated, fix_issues)
        issues.extend(price_issues)

        # Validate currency
        currency = product.get("currency", "EUR")
        if currency and currency.upper() not in self.VALID_CURRENCIES:
            issues.append(ValidationIssue(
                field="currency",
                severity=ValidationSeverity.WARNING,
                message=f"Unknown currency code: {currency}",
                suggested_fix="Use valid ISO currency code"
            ))

        # Validate URL
        url_issues = self._validate_url(product.get("url"), "url")
        issues.extend(url_issues)

        # Validate image URL
        image_issues = self._validate_image_url(product, validated, fix_issues)
        issues.extend(image_issues)

        # Validate alpha_acid (for hops)
        if product.get("category") == "hops":
            alpha_issues = self._validate_alpha_acid(
                product, validated, fix_issues)
            issues.extend(alpha_issues)

        # Validate stock information
        stock_issues = self._validate_stock(product, validated, fix_issues)
        issues.extend(stock_issues)

        is_valid = not any(
            i.severity == ValidationSeverity.ERROR for i in issues)

        return ValidationResult(
            is_valid=is_valid,
            product=validated,
            issues=issues
        )

    def validate_batch(
        self,
        products: List[Dict[str, Any]],
        fix_issues: bool = True
    ) -> Dict[str, Any]:
        """
        Validate a batch of products.

        Args:
            products: List of product dictionaries
            fix_issues: Whether to attempt auto-fixes

        Returns:
            Summary with valid products, invalid products, and statistics
        """
        valid_products = []
        invalid_products = []
        all_issues = []

        for product in products:
            result = self.validate_product(product, fix_issues)

            if result.is_valid:
                valid_products.append(result.product)
            else:
                invalid_products.append({
                    "product": result.product,
                    "issues": result.issues
                })

            all_issues.extend(result.issues)

        # Aggregate statistics
        issue_counts = {}
        for issue in all_issues:
            key = f"{issue.severity.value}:{issue.field}"
            issue_counts[key] = issue_counts.get(key, 0) + 1

        return {
            "total_products": len(products),
            "valid_count": len(valid_products),
            "invalid_count": len(invalid_products),
            "valid_products": valid_products,
            "invalid_products": invalid_products,
            "issue_summary": issue_counts,
            "validation_rate": len(valid_products) / len(products) if products else 0
        }

    def _validate_price(
        self,
        product: Dict,
        validated: Dict,
        fix_issues: bool
    ) -> List[ValidationIssue]:
        """Validate and normalize price field."""
        issues = []
        price = product.get("price")

        if price is None:
            issues.append(ValidationIssue(
                field="price",
                severity=ValidationSeverity.WARNING,
                message="Missing price information"
            ))
            return issues

        # Check if price is a string with currency symbol
        if isinstance(price, str):
            # Try to extract numeric value
            match = re.search(r'(\d+(?:[.,]\d+)?)', price.replace(" ", ""))
            if match:
                try:
                    numeric_price = Decimal(match.group(1).replace(",", "."))
                    if fix_issues:
                        validated["price"] = float(numeric_price)
                    issues.append(ValidationIssue(
                        field="price",
                        severity=ValidationSeverity.INFO,
                        message=f"Extracted numeric price from string: '{price}' -> {numeric_price}"
                    ))
                except InvalidOperation:
                    issues.append(ValidationIssue(
                        field="price",
                        severity=ValidationSeverity.ERROR,
                        message=f"Cannot parse price: '{price}'"
                    ))
            else:
                issues.append(ValidationIssue(
                    field="price",
                    severity=ValidationSeverity.ERROR,
                    message=f"Price is not numeric: '{price}'"
                ))
        elif not isinstance(price, (int, float, Decimal)):
            issues.append(ValidationIssue(
                field="price",
                severity=ValidationSeverity.ERROR,
                message=f"Invalid price type: {type(price).__name__}"
            ))

        # Check for negative or zero prices
        try:
            if isinstance(validated.get("price"), (int, float, Decimal)):
                if validated["price"] <= 0:
                    issues.append(ValidationIssue(
                        field="price",
                        severity=ValidationSeverity.WARNING,
                        message=f"Price is zero or negative: {validated['price']}"
                    ))
        except (TypeError, ValueError):
            pass

        return issues

    def _validate_url(
        self,
        url: Optional[str],
        field_name: str
    ) -> List[ValidationIssue]:
        """Validate URL format."""
        issues = []

        if not url:
            return issues

        try:
            parsed = urlparse(url)
            if not parsed.scheme or not parsed.netloc:
                issues.append(ValidationIssue(
                    field=field_name,
                    severity=ValidationSeverity.WARNING,
                    message=f"Invalid URL format: {url[:100]}"
                ))
        except Exception:
            issues.append(ValidationIssue(
                field=field_name,
                severity=ValidationSeverity.WARNING,
                message=f"URL parsing failed: {url[:100]}"
            ))

        return issues

    def _validate_image_url(
        self,
        product: Dict,
        validated: Dict,
        fix_issues: bool
    ) -> List[ValidationIssue]:
        """Validate image URL, detect placeholders."""
        issues = []
        image_url = product.get("image_url")

        if not image_url:
            issues.append(ValidationIssue(
                field="image_url",
                severity=ValidationSeverity.INFO,
                message="No image URL provided"
            ))
            return issues

        # Check for SVG placeholder data
        if re.search(self.SVG_PLACEHOLDER_PATTERN, image_url):
            issues.append(ValidationIssue(
                field="image_url",
                severity=ValidationSeverity.WARNING,
                message="Image URL contains SVG placeholder data",
                suggested_fix="Extract actual image URL from data-src or lazy-load attribute"
            ))
            if fix_issues:
                validated["image_url"] = None

        # Check for malformed URLs (like missing scheme after domain)
        if image_url.startswith("http") and "data:image" in image_url:
            issues.append(ValidationIssue(
                field="image_url",
                severity=ValidationSeverity.WARNING,
                message="Image URL is corrupted (domain + data URI)",
                suggested_fix="Re-scrape with correct image selector"
            ))
            if fix_issues:
                # Try to extract valid URL before corruption
                match = re.match(
                    r'(https?://[^"]+\.(png|jpg|jpeg|gif|webp))', image_url, re.I)
                if match:
                    validated["image_url"] = match.group(1)
                else:
                    validated["image_url"] = None

        return issues

    def _validate_alpha_acid(
        self,
        product: Dict,
        validated: Dict,
        fix_issues: bool
    ) -> List[ValidationIssue]:
        """Validate alpha acid for hops."""
        issues = []
        alpha = product.get("alpha_acid")

        if alpha is None:
            issues.append(ValidationIssue(
                field="alpha_acid",
                severity=ValidationSeverity.INFO,
                message="No alpha acid value for hop"
            ))
            return issues

        try:
            value = None
            if isinstance(alpha, str):
                # Extract numeric value
                match = re.search(r'(\d+(?:[.,]\d+)?)', alpha)
                if match:
                    value = float(match.group(1).replace(",", "."))
                    if fix_issues:
                        validated["alpha_acid"] = value
            else:
                value = float(alpha)

            # Check reasonable range (0-30% typical for hops)
            if value is not None:
                if 0 < value <= 30:
                    pass  # Valid range
                else:
                    issues.append(ValidationIssue(
                        field="alpha_acid",
                        severity=ValidationSeverity.WARNING,
                        message=f"Alpha acid {value}% outside typical range (0-30%)"
                    ))
            else:
                issues.append(ValidationIssue(
                    field="alpha_acid",
                    severity=ValidationSeverity.WARNING,
                    message=f"Cannot extract numeric alpha acid from: {alpha}"
                ))
        except (ValueError, TypeError):
            issues.append(ValidationIssue(
                field="alpha_acid",
                severity=ValidationSeverity.WARNING,
                message=f"Cannot parse alpha acid: {alpha}"
            ))

        return issues

    def _validate_stock(
        self,
        product: Dict,
        validated: Dict,
        fix_issues: bool
    ) -> List[ValidationIssue]:
        """Validate stock information."""
        issues = []

        in_stock = product.get("in_stock")
        stock_qty = product.get("stock_quantity")

        # Ensure boolean type for in_stock
        if in_stock is not None and not isinstance(in_stock, bool):
            if fix_issues:
                validated["in_stock"] = bool(in_stock)

        # Check consistency between in_stock and stock_quantity
        if stock_qty is not None:
            try:
                qty = int(stock_qty)
                if qty <= 0 and in_stock:
                    issues.append(ValidationIssue(
                        field="in_stock",
                        severity=ValidationSeverity.WARNING,
                        message=f"in_stock=True but stock_quantity={qty}"
                    ))
            except (ValueError, TypeError):
                issues.append(ValidationIssue(
                    field="stock_quantity",
                    severity=ValidationSeverity.WARNING,
                    message=f"Cannot parse stock quantity: {stock_qty}"
                ))

        return issues
