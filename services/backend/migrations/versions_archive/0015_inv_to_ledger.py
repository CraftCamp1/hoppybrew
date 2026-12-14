import logging
"""Migrate existing inventory to stock ledger

Revision ID: 0015_inv_to_ledger
Revises: 0014_add_stock_ledger
Create Date: 2024-12-17

This migration:
1. Copies existing InventoryFermentable items to stock_items + stock_transactions
2. Copies existing InventoryHop items to stock_items + stock_transactions
3. Copies existing InventoryYeast items to stock_items + stock_transactions
4. Copies existing InventoryMisc items to stock_items + stock_transactions

The original inventory tables are kept for backward compatibility but will be deprecated.
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.sql import text
from datetime import datetime


# revision identifiers, used by Alembic.
revision = '0015_inv_to_ledger'
down_revision = '0014_add_stock_ledger'
branch_labels = None
depends_on = None


def upgrade():
    conn = op.get_bind()
    inspector = sa.inspect(conn)

    # Get current timestamp for transactions
    now = datetime.utcnow().isoformat()

    # ==========================================================================
    # Migrate Fermentables
    # ==========================================================================
    fermentables = conn.execute(text("""
        SELECT id, name, type, origin, supplier, amount, cost_per_unit, 
               lot_number, expiry_date, notes
        FROM inventory_fermentables
        WHERE amount IS NOT NULL AND amount > 0
    """)).fetchall()

    for ferm in fermentables:
        # Determine subcategory from type
        subcategory = ferm[2] if ferm[2] else 'grain'

        # Create stock item
        result = conn.execute(text("""
            INSERT INTO stock_items 
                (name, category, subcategory, default_unit, storage_location, notes, is_active, created_at, updated_at)
            VALUES 
                (:name, 'fermentable', :subcategory, 'kg', :origin, :notes, true, :now, :now)
            RETURNING id
        """), {
            'name': ferm[1] or 'Unknown Fermentable',
            'subcategory': subcategory,
            'origin': ferm[3],  # Use origin as storage location hint
            'notes': ferm[9],
            'now': now
        })
        stock_item_id = result.fetchone()[0]

        # Create initial purchase transaction
        # amount is in kg, convert to grams for consistency if needed
        amount = ferm[5] if ferm[5] else 0
        unit_cost = ferm[6] if ferm[6] else None
        total_cost = (amount * unit_cost) if (amount and unit_cost) else None

        conn.execute(text("""
            INSERT INTO stock_transactions
                (stock_item_id, transaction_type, quantity, unit, unit_cost, total_cost,
                 supplier_name, lot_number, expiry_date, notes, transaction_date, created_at)
            VALUES
                (:stock_item_id, 'purchase', :quantity, 'kg', :unit_cost, :total_cost,
                 :supplier, :lot_number, :expiry_date, 'Migrated from legacy inventory', :now, :now)
        """), {
            'stock_item_id': stock_item_id,
            'quantity': amount,
            'unit_cost': unit_cost,
            'total_cost': total_cost,
            'supplier': ferm[4],
            'lot_number': ferm[7],
            'expiry_date': ferm[8],
            'now': now
        })

    logging.info(f"Migrated {len(fermentables)} fermentables to stock ledger")

    # ==========================================================================
    # Migrate Hops
    # ==========================================================================
    hops = conn.execute(text("""
        SELECT id, name, origin, type, form, alpha, amount, notes
        FROM inventory_hops
        WHERE amount IS NOT NULL AND amount > 0
    """)).fetchall()

    for hop in hops:
        # Determine subcategory from form
        subcategory = hop[4] if hop[4] else 'pellet'

        # Create stock item
        result = conn.execute(text("""
            INSERT INTO stock_items 
                (name, category, subcategory, default_unit, storage_location, notes, is_active, created_at, updated_at)
            VALUES 
                (:name, 'hop', :subcategory, 'g', :origin, :notes, true, :now, :now)
            RETURNING id
        """), {
            'name': hop[1] or 'Unknown Hop',
            'subcategory': subcategory,
            'origin': hop[2],
            'notes': hop[7],
            'now': now
        })
        stock_item_id = result.fetchone()[0]

        # Create initial purchase transaction
        # amount is typically in grams for hops
        amount = hop[6] if hop[6] else 0

        conn.execute(text("""
            INSERT INTO stock_transactions
                (stock_item_id, transaction_type, quantity, unit, notes, transaction_date, created_at)
            VALUES
                (:stock_item_id, 'purchase', :quantity, 'g', 'Migrated from legacy inventory', :now, :now)
        """), {
            'stock_item_id': stock_item_id,
            'quantity': amount,
            'now': now
        })

    logging.info(f"Migrated {len(hops)} hops to stock ledger")

    # ==========================================================================
    # Migrate Yeasts
    # ==========================================================================
    inventory_yeast_columns = {c["name"] for c in inspector.get_columns("inventory_yeasts")}
    yeast_expiry_col = (
        "expiry_date" if "expiry_date" in inventory_yeast_columns else "NULL::timestamp AS expiry_date"
    )
    yeasts = conn.execute(
        text(
            f"""
        SELECT id, name, laboratory, type, form, amount, notes, {yeast_expiry_col}
        FROM inventory_yeasts
        WHERE amount IS NOT NULL AND amount > 0
    """  # nosec B608 # yeast_expiry_col is one of two constant fragments
        )
    ).fetchall()

    for yeast in yeasts:
        # Determine subcategory from form
        subcategory = yeast[4] if yeast[4] else 'dry'

        # Create stock item - include laboratory in name for clarity
        name = yeast[1] or 'Unknown Yeast'
        if yeast[2]:  # laboratory
            name = f"{yeast[2]} {name}"

        result = conn.execute(text("""
            INSERT INTO stock_items 
                (name, category, subcategory, default_unit, notes, is_active, created_at, updated_at)
            VALUES 
                (:name, 'yeast', :subcategory, 'pkg', :notes, true, :now, :now)
            RETURNING id
        """), {
            'name': name,
            'subcategory': subcategory,
            'notes': yeast[6],
            'now': now
        })
        stock_item_id = result.fetchone()[0]

        # Create initial purchase transaction
        # For yeast, amount is typically in packages or grams
        amount = yeast[5] if yeast[5] else 0

        conn.execute(text("""
            INSERT INTO stock_transactions
                (stock_item_id, transaction_type, quantity, unit, expiry_date, notes, transaction_date, created_at)
            VALUES
                (:stock_item_id, 'purchase', :quantity, 'pkg', :expiry_date, 'Migrated from legacy inventory', :now, :now)
        """), {
            'stock_item_id': stock_item_id,
            'quantity': amount,
            'expiry_date': yeast[7],
            'now': now
        })

    logging.info(f"Migrated {len(yeasts)} yeasts to stock ledger")

    # ==========================================================================
    # Migrate Miscellaneous Items
    # ==========================================================================
    miscs = conn.execute(text("""
        SELECT id, name, type, use, amount, notes, amount_is_weight
        FROM inventory_miscs
        WHERE amount IS NOT NULL AND amount > 0
    """)).fetchall()

    for misc in miscs:
        # Determine subcategory from type
        subcategory = misc[2] if misc[2] else 'other'

        # Determine unit based on amount_is_weight
        unit = 'g' if misc[6] else 'ml'

        result = conn.execute(text("""
            INSERT INTO stock_items 
                (name, category, subcategory, default_unit, notes, is_active, created_at, updated_at)
            VALUES 
                (:name, 'misc', :subcategory, :unit, :notes, true, :now, :now)
            RETURNING id
        """), {
            'name': misc[1] or 'Unknown Item',
            'subcategory': subcategory,
            'unit': unit,
            'notes': misc[5],
            'now': now
        })
        stock_item_id = result.fetchone()[0]

        # Create initial purchase transaction
        amount = misc[4] if misc[4] else 0

        conn.execute(text("""
            INSERT INTO stock_transactions
                (stock_item_id, transaction_type, quantity, unit, notes, transaction_date, created_at)
            VALUES
                (:stock_item_id, 'purchase', :quantity, :unit, 'Migrated from legacy inventory', :now, :now)
        """), {
            'stock_item_id': stock_item_id,
            'quantity': amount,
            'unit': unit,
            'now': now
        })

    logging.info(f"Migrated {len(miscs)} misc items to stock ledger")


def downgrade():
    # Note: This doesn't restore the original inventory tables - they're still there
    # This just removes the migrated stock_items and their transactions
    conn = op.get_bind()

    # Delete transactions with migration note
    conn.execute(text("""
        DELETE FROM stock_transactions 
        WHERE notes = 'Migrated from legacy inventory'
    """))

    # Delete stock items that have no remaining transactions
    conn.execute(text("""
        DELETE FROM stock_items 
        WHERE id NOT IN (SELECT DISTINCT stock_item_id FROM stock_transactions)
    """))
