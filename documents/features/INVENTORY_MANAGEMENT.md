# Inventory Management Integration

This document describes the inventory management integration implemented for HoppyBrew Issue #3.

## Overview

The inventory management system tracks ingredient consumption for batches, maintains an audit trail of all inventory changes, and provides real-time availability warnings during batch creation.

## Backend Implementation

### Database Models

#### BatchIngredient
Tracks ingredient consumption for each batch.

**Fields:**
- `id`: Primary key
- `batch_id`: Foreign key to batches table
- `inventory_item_id`: ID of the inventory item consumed
- `inventory_item_type`: Type of ingredient ('hop', 'fermentable', 'yeast', 'misc')
- `quantity_used`: Amount consumed
- `unit`: Unit of measurement (kg, g, L, ml, etc.)
- `created_at`: Timestamp of consumption

#### InventoryTransaction
Provides complete audit trail for all inventory changes.

**Fields:**
- `id`: Primary key
- `inventory_item_id`: ID of the inventory item
- `inventory_item_type`: Type of ingredient
- `transaction_type`: Type of transaction ('addition', 'consumption', 'adjustment')
- `quantity_change`: Amount changed (positive for addition, negative for consumption)
- `quantity_before`: Stock level before transaction
- `quantity_after`: Stock level after transaction
- `unit`: Unit of measurement
- `reference_type`: Type of related entity (e.g., 'batch', 'manual')
- `reference_id`: ID of related entity
- `notes`: Optional notes about the transaction
- `created_at`: Timestamp of transaction

### API Endpoints

#### Which stock item an ingredient is

One rule, on the server (`inventory_service.StockBook.find`), used by the
availability check of a recipe, the planning cards, the list on brew day and
what a brew takes:

1. **The batch's link**: the shop's product linked to the ingredient for this
   batch (`batches.ingredient_sourcing`), and the stock item of that product.
   The pairing dialog on the planning card makes it, and so does ordering an
   ingredient there is none of in stock.
2. **The recipe's link**: the ingredient's `stock_item_id`.
3. **The name**: a stock item of the same category with exactly that name, in
   any case and spacing.

An item that is no longer in use (`is_active` false) is passed over, and found
by its name only when nothing else has it. When several items match, all count
as on hand and the fullest is taken from.

The person can pick another stock item in the list. That choice is what is
used, for this time only: it is not saved as a link.

#### GET /batches/{batch_id}/stock
Each of the batch's ingredients with its stock. A juice, measured in litres,
and an ingredient set to nothing are left out.

**Response:**
```json
[
  {
    "inventory_item_type": "hop",
    "inventory_item_id": 5,
    "name": "Cascade",
    "amount": 50,
    "unit": "g",
    "on_hand": 100,
    "stock_item": { "id": 3, "name": "Cascade 100 g", "unit": "g", "on_hand": 100 },
    "matched_by": "product",
    "status": "open",
    "taken": null
  }
]
```

- `unit` is what `amount` is in; `null` when the batch does not say.
- `on_hand` is in kilograms for a fermentable and grams for a hop or misc;
  `stock_item.on_hand` is in the item's own unit.
- `matched_by` is `product`, `recipe` or `name`, in the order above.
- `status` is `open`, `taken` (by this batch; `taken` says how much, and from
  what) or `imported` (a Brewfather import took it).

#### POST /batches/{batch_id}/consume-ingredients
Deducts ingredients from inventory for a batch.

**Request Body:**
```json
{
  "ingredients": [
    {
      "inventory_item_id": 5,
      "inventory_item_type": "hop",
      "quantity_used": 50,
      "unit": "g"
    }
  ]
}
```

The batch is the one in the path. A line's own `batch_id` is optional; if a
line sends one that differs from the path id, the request is refused with 422
and nothing is consumed (#523).

A line may name the `stock_item_id` to take from; left out, it is found by the
rule above. An id that does not exist is a 404 and nothing is taken.

**Response** (the lists hold the lines each is about):
```json
{
  "message": "Ingredients consumed successfully",
  "batch_id": 1,
  "consumed_count": 1,
  "transactions_created": 1,
  "already_consumed": [],
  "covered_by_import": [],
  "ledger_skipped": [],
  "ledger_warnings": []
}
```

- A line is taken **once**, however often it is sent: the next time it is
  listed under `already_consumed`.
- What a Brewfather import already took is not taken again
  (`covered_by_import`).
- Too little in stock is a warning, not a refusal (`ledger_warnings`): the
  ingredient is in the kettle, and it is the count that was wrong.
- A line with no stock item, or whose unit the item cannot be counted in, is
  recorded for the batch but changes no stock (`ledger_skipped`).
- Weights are converted into the stock item's unit, and so are ml and l.

#### POST /batches/{batch_id}/return-ingredients
Puts what this batch took back into stock, for the lines named. The records the
consumption wrote are removed, so the stock is as it was and the line can be
taken again. Uses written on the inventory page and those of an import are left
alone, and are listed under `not_taken`.

```json
{
  "ingredients": [{ "inventory_item_id": 5, "inventory_item_type": "hop" }]
}
```

#### GET /batches/{batch_id}/ingredient-tracking
Retrieves ingredient consumption tracking for a batch.

**Response:**
```json
{
  "batch_id": 1,
  "batch_name": "Test Batch",
  "consumed_ingredients": [
    {
      "id": 1,
      "batch_id": 1,
      "inventory_item_id": 5,
      "inventory_item_type": "hop",
      "quantity_used": 0.5,
      "unit": "kg",
      "created_at": "2024-01-01T12:00:00"
    }
  ],
  "transactions": [
    {
      "id": 1,
      "inventory_item_id": 5,
      "inventory_item_type": "hop",
      "transaction_type": "consumption",
      "quantity_change": -0.5,
      "quantity_before": 10.0,
      "quantity_after": 9.5,
      "unit": "kg",
      "reference_type": "batch",
      "reference_id": 1,
      "notes": "Consumed for batch Test Batch",
      "created_at": "2024-01-01T12:00:00"
    }
  ]
}
```

#### GET /batches/check-inventory-availability/{recipe_id}
Checks inventory availability for a recipe's ingredients against the stock
ledger, found by the rule above. Quantities are in the unit the recipe stores:
hops in grams (#113), fermentables in kilograms. For those and for miscs, ledger
entries written in another mass unit (g, kg, oz, lb) are converted first (#523);
yeasts are summed as written.

**Response:**
```json
[
  {
    "inventory_item_id": 5,
    "inventory_item_type": "hop",
    "name": "Cascade",
    "available_quantity": 100.0,
    "required_quantity": 30.0,
    "unit": "g",
    "is_available": true,
    "warning_level": null
  },
  {
    "inventory_item_id": 12,
    "inventory_item_type": "fermentable",
    "name": "Pale Malt",
    "available_quantity": 0.2,
    "required_quantity": 5.0,
    "unit": "kg",
    "is_available": false,
    "warning_level": "out_of_stock"
  }
]
```

**Warning Levels:**
- `null`: Sufficient stock available
- `"low_stock"`: Less than 1.5x required quantity available
- `"out_of_stock"`: Insufficient stock to fulfill recipe requirements

## Frontend Implementation

### Composables

#### useInventory Extension
The calls, in `useInventory`:

```typescript
// Check inventory availability for a recipe
const { data, error } = await checkInventoryAvailability(recipeId)

// Take a batch's ingredients from stock, and put them back
const { data, error } = await consumeIngredients(batchId, lines)
const { data, error } = await returnIngredients(batchId, lines)

// Get ingredient tracking for a batch
const { data, error } = await getIngredientTracking(batchId)
```

### Taking a batch's ingredients from stock

`BatchStockDialog.vue` is the list, `useBatchStock` its state and
`batchStockList.ts` what each row proposes and sends. It opens in two places:

- **Start Brew Day** on the planning card. Each ingredient is ticked, with the
  stock item it comes from and the full amount. A line can be unticked, or
  changed to another amount or stock item. The button starts the brew day, and
  then takes what is ticked. The message that says so has an **Undo**.
- **Stock for this batch** in the batch's menu, at any time. It shows what was
  taken, to put back, and takes for a batch that was brewed without it.

Stock never stops a brew day. With nothing in stock to take there is no list.
When the stock cannot be read, or not within six seconds, the brew day starts,
and a message says that nothing was taken and opens the list. A viewer sees
neither the button nor the menu item.

The planning cards show **On Hand** from the same `GET /batches/{id}/stock`, and
"Taken" once this batch has taken the ingredient.

### Components

#### InventoryAvailabilityCheck
Displays real-time inventory availability during batch creation.

**Features:**
- Automatically checks availability when recipe is selected
- Color-coded warnings:
  - Green: Sufficient stock
  - Yellow: Low stock warning
  - Red: Out of stock
- Shows required vs available quantities for each ingredient
- Displays warning banner if any ingredients are out of stock

**Usage:**
```vue
<InventoryAvailabilityCheck :recipe-id="selectedRecipeId" />
```

## Testing

### Backend Tests
9 comprehensive tests covering:
- ✅ Successful ingredient consumption
- ✅ Invalid batch handling
- ✅ Ingredient tracking retrieval
- ✅ Empty batch tracking
- ✅ Invalid batch tracking
- ✅ Inventory availability checking
- ✅ Invalid recipe availability check
- ✅ Batch deletion cascade (removes batch_ingredients)

All tests pass with 100% success rate.

### Running Tests
```bash
cd services/backend
python -m pytest tests/test_endpoints/test_inventory_management.py tests/test_modules/test_stock_at_brew.py -v
```

## Database Migration

A migration file has been created to add the new tables:

**File:** `services/backend/migrations/versions/0007_add_inventory_tracking.py`

**Tables Created:**
- `batch_ingredients` with indexes on batch_id and inventory_item_id
- `inventory_transactions` with indexes on item_id, created_at, and transaction_type

**To Apply Migration:**
```bash
cd services/backend
alembic upgrade head
```

## Usage Examples

### Backend: Consuming Ingredients
```python
# Example: Consume ingredients for a batch
from fastapi import Depends
from sqlalchemy.orm import Session
from database import get_db
import Database.Schemas as schemas

consume_request = schemas.ConsumeIngredientsRequest(
    ingredients=[
        schemas.ConsumeIngredientLine(
            inventory_item_id=5,
            inventory_item_type="hop",
            quantity_used=0.5,
            unit="kg"
        )
    ]
)

# POST to /batches/1/consume-ingredients
```

### Frontend: Checking Availability
```vue
<template>
  <div>
    <select v-model="selectedRecipe">
      <option v-for="recipe in recipes" :value="recipe.id">
        {{ recipe.name }}
      </option>
    </select>
    
    <!-- Automatically shows availability when recipe is selected -->
    <InventoryAvailabilityCheck 
      v-if="selectedRecipe" 
      :recipe-id="selectedRecipe" 
    />
  </div>
</template>
```

## Future Enhancements

Potential improvements for future iterations:

1. **Inventory Forecasting**: Predict when ingredients will run out based on usage patterns
2. **Substitution Suggestions**: Suggest alternative ingredients when stock is low
3. **Bulk Operations**: Support consuming ingredients for multiple batches at once
4. **Export Reports**: Generate inventory usage reports for accounting
5. **Real-time Notifications**: Alert users when ingredients reach low stock threshold
6. **Master Inventory System**: Create separate master inventory tables independent of batches

## Security Considerations

- All endpoints validate batch and inventory item existence
- Taking more than there is in stock is recorded and reported, not refused
- Transaction logging provides complete audit trail
- No security vulnerabilities detected by CodeQL analysis

## Related Issues

- Implements: #3 - Inventory Management Integration
- Depends on: #1 - Batch Status (already implemented)
- Blocks: #8 (not specified in this implementation)
