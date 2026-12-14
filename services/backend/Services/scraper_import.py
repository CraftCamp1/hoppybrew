"""
Scraper Data Import Service

Imports scraped product data from CSV/JSON files into the database.
Handles currency conversion, validation, and deduplication.
"""

import csv
import json
from logger_config import get_logger
from pathlib import Path
from typing import Dict, List, Any, Optional


from Services.currency_service import get_currency_service
from Services.scraper_validation import ScraperDataValidator
from Database.timestamps import utc_now

logger = get_logger(__name__)


class ScraperDataImporter:
    """
    Imports scraped product data into the system.

    Features:
    - Reads CSV and JSON scraper output files
    - Validates data quality
    - Converts prices to EUR
    - Deduplicates products
    - Reports import statistics
    """

    def __init__(
        self,
        target_currency: str = "EUR",
        validate_data: bool = True,
        fix_issues: bool = True
    ):
        """
        Initialize importer.

        Args:
            target_currency: Convert all prices to this currency
            validate_data: Whether to validate data before import
            fix_issues: Whether to auto-fix validation issues
        """
        self.target_currency = target_currency.upper()
        self.validate_data = validate_data
        self.fix_issues = fix_issues
        self.currency_service = get_currency_service()
        self.validator = ScraperDataValidator()

    def import_from_file(
        self,
        file_path: str | Path,
        supplier_name: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Import products from a CSV or JSON file.

        Args:
            file_path: Path to the data file
            supplier_name: Override supplier name (optional)

        Returns:
            Import result with statistics
        """
        file_path = Path(file_path)

        if not file_path.exists():
            return {
                "success": False,
                "error": f"File not found: {file_path}",
                "products": []
            }

        # Read data based on file type
        if file_path.suffix.lower() == '.csv':
            products = self._read_csv(file_path)
        elif file_path.suffix.lower() == '.json':
            products = self._read_json(file_path)
        else:
            return {
                "success": False,
                "error": f"Unsupported file format: {file_path.suffix}",
                "products": []
            }

        # Process and import
        return self.import_products(products, supplier_name)

    def import_products(
        self,
        products: List[Dict[str, Any]],
        supplier_name: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Import a list of product dictionaries.

        Args:
            products: List of product data dictionaries
            supplier_name: Override supplier name (optional)

        Returns:
            Import result with processed products and statistics
        """
        result = {
            "success": True,
            "total_input": len(products),
            "valid_count": 0,
            "invalid_count": 0,
            "converted_count": 0,
            "skipped_count": 0,
            "products": [],
            "invalid_products": [],
            "errors": [],
            "warnings": []
        }

        if not products:
            result["warnings"].append("No products to import")
            return result

        # Step 1: Validate
        if self.validate_data:
            validation_result = self.validator.validate_batch(
                products,
                fix_issues=self.fix_issues
            )

            result["valid_count"] = validation_result["valid_count"]
            result["invalid_count"] = validation_result["invalid_count"]
            result["validation_rate"] = validation_result["validation_rate"]

            # Use validated products
            products_to_process = validation_result["valid_products"]

            # Track invalid ones
            for invalid in validation_result["invalid_products"]:
                result["invalid_products"].append({
                    "product": invalid["product"],
                    "issues": [i.to_dict() for i in invalid["issues"]]
                })
        else:
            products_to_process = products
            result["valid_count"] = len(products)

        # Step 2: Convert currencies
        processed_products = []
        for product in products_to_process:
            try:
                processed = self._process_product(product, supplier_name)
                if processed:
                    processed_products.append(processed)
                else:
                    result["skipped_count"] += 1
            except Exception as e:
                logger.error(f"Error processing product: {e}")
                result["errors"].append(str(e))
                result["skipped_count"] += 1

        # Step 3: Deduplicate
        deduped = self._deduplicate_products(processed_products)

        result["products"] = deduped
        result["output_count"] = len(deduped)
        result["duplicate_count"] = len(processed_products) - len(deduped)

        # Generate summary
        result["summary"] = self._generate_summary(result)

        return result

    def _process_product(
        self,
        product: Dict[str, Any],
        supplier_override: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """Process a single product."""
        # Skip if missing essential fields
        if not product.get("name") or not product.get("url"):
            return None

        processed = product.copy()

        # Override supplier if specified
        if supplier_override:
            processed["supplier"] = supplier_override

        # Convert currency if needed
        price = product.get("price")
        currency = product.get("currency", "EUR").upper()

        if price is not None and currency != self.target_currency:
            try:
                original_price = float(price)
                converted_price = self.currency_service.convert(
                    original_price,
                    currency,
                    self.target_currency
                )

                # Store original and converted
                processed["price_original"] = original_price
                processed["currency_original"] = currency
                processed["price"] = float(converted_price)
                processed["currency"] = self.target_currency

                logger.debug(
                    f"Converted {original_price} {currency} -> "
                    f"{converted_price} {self.target_currency}"
                )
            except Exception as e:
                logger.warning(f"Currency conversion failed: {e}")
                # Keep original values

        # Normalize category
        if "category" in processed:
            processed["category"] = self._normalize_category(
                processed["category"])

        # Add import timestamp
        processed["imported_at"] = utc_now().isoformat()

        return processed

    def _deduplicate_products(
        self,
        products: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Remove duplicate products based on URL."""
        seen_urls = set()
        unique = []

        for product in products:
            url = product.get("url", "")
            if url and url not in seen_urls:
                seen_urls.add(url)
                unique.append(product)
            elif not url:
                # Keep products without URL but they might be duplicates
                unique.append(product)

        return unique

    def _normalize_category(self, category: str) -> str:
        """Normalize category names."""
        if not category:
            return "other"

        category = category.lower().strip()

        mappings = {
            "malts": ["malt", "malts", "slad", "slady"],
            "hops": ["hop", "hops", "chmel", "chmele"],
            "yeasts": ["yeast", "yeasts", "kvasnice", "kvasinky"],
            "adjuncts": ["sugar", "sugars", "spice", "spices", "flake", "flakes"]
        }

        for standard, variations in mappings.items():
            if category in variations or any(v in category for v in variations):
                return standard

        return category

    def _read_csv(self, file_path: Path) -> List[Dict[str, Any]]:
        """Read products from CSV file."""
        products = []

        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    # Convert numeric fields
                    product = dict(row)

                    # Parse price
                    if product.get("price"):
                        try:
                            product["price"] = float(product["price"])
                        except (ValueError, TypeError):
                            pass

                    # Parse stock quantity
                    if product.get("stock_quantity"):
                        try:
                            product["stock_quantity"] = int(
                                float(product["stock_quantity"]))
                        except (ValueError, TypeError):
                            product["stock_quantity"] = None

                    # Parse boolean fields
                    if "in_stock" in product:
                        product["in_stock"] = str(
                            product["in_stock"]).lower() in ('true', '1', 'yes')

                    products.append(product)

        except Exception as e:
            logger.error(f"Error reading CSV {file_path}: {e}")

        return products

    def _read_json(self, file_path: Path) -> List[Dict[str, Any]]:
        """Read products from JSON file."""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            # Handle both list and dict formats
            if isinstance(data, list):
                return data
            elif isinstance(data, dict):
                # Try common wrapper keys
                for key in ['products', 'items', 'data', 'results']:
                    if key in data and isinstance(data[key], list):
                        return data[key]
                # Single product
                return [data]

        except Exception as e:
            logger.error(f"Error reading JSON {file_path}: {e}")

        return []

    def _generate_summary(self, result: Dict[str, Any]) -> str:
        """Generate human-readable import summary."""
        lines = [
            "Import Summary",
            "--------------",
            f"Input products: {result['total_input']}",
            f"Valid: {result['valid_count']}",
            f"Invalid: {result['invalid_count']}",
            f"Skipped: {result.get('skipped_count', 0)}",
            f"Duplicates removed: {result.get('duplicate_count', 0)}",
            f"Final output: {result.get('output_count', len(result['products']))}",
        ]

        if result.get("validation_rate"):
            lines.append(f"Validation rate: {result['validation_rate']:.1%}")

        if result.get("errors"):
            lines.append(f"Errors: {len(result['errors'])}")

        return "\n".join(lines)


def import_scraped_file(
    file_path: str,
    target_currency: str = "EUR",
    validate: bool = True
) -> Dict[str, Any]:
    """
    Convenience function to import a scraped data file.

    Args:
        file_path: Path to CSV or JSON file
        target_currency: Target currency for price conversion
        validate: Whether to validate data

    Returns:
        Import result dictionary
    """
    importer = ScraperDataImporter(
        target_currency=target_currency,
        validate_data=validate
    )
    return importer.import_from_file(file_path)
