# Equipment Profiles Management

This document describes the equipment profiles management features implemented in HoppyBrew.

## Overview

Equipment profiles allow brewers to track their brewing equipment specifications, efficiency metrics, and associate equipment with batches for accurate brewing calculations.

## Features

### 1. Equipment Profile Management (CRUD)

**List all equipment profiles:**
```http
GET /equipment-profiles
```

**Get specific equipment profile:**
```http
GET /equipment-profiles/{profile_id}
```

**Create equipment profile:**
```http
POST /equipment-profiles
Content-Type: application/json

{
  "name": "10 Gallon Electric Brewery",
  "batch_size": 23,
  "boil_size": 38,
  "brewhouse_efficiency": 75.0,
  "mash_efficiency": 85.0,
  "evap_rate": 12,
  "boil_time": 60,
  "trub_chiller_loss": 2,
  "lauter_deadspace": 1
}
```

**Update equipment profile:**
```http
PUT /equipment-profiles/{profile_id}
Content-Type: application/json

{
  "brewhouse_efficiency": 78.0
}
```

**Delete equipment profile:**
```http
DELETE /equipment-profiles/{profile_id}
```

A create answers `201` with the profile; a delete answers `204` with no body.

The router was mounted at `/equipment` until #233. Those paths still answer
for one release, with a `Deprecation: true` header and a warning in the log
(`deprecated path GET /api/equipment called; use GET /api/equipment-profiles`).

### 2. Efficiency Tracking

Equipment profiles now include two efficiency fields:

- **brewhouse_efficiency**: Overall efficiency from grain to fermenter (typically 70-80%)
- **mash_efficiency**: Efficiency of the mash conversion process (typically 80-90%)

These values help predict actual gravity readings and adjust recipes accordingly.

### 3. Batch-Equipment Association

Batches can now be associated with equipment profiles:

```python
# Create a batch with equipment
batch = Batches(
    batch_name="IPA Batch #5",
    recipe_id=recipe_id,
    equipment_id=equipment_id,  # Associate with equipment
    batch_size=20.0,
    # ... other fields
)
```

This association allows:
- Tracking which equipment was used for each batch
- Accessing equipment specifications during brewing
- Historical analysis of equipment performance

### 4. Measured Losses

Losses are not predicted from typed-in guesses any more (#457). The brew day
records the volume at each step, `modules/brew_losses.py` derives each loss
by difference, and the equipment endpoints return the averages over recent
brews on each profile as `measured_from_brews`. The batch planner plans its
water from those averages first, then from a typed profile value above 0, and
only then from a labelled default.

Three optional measurements inside the steps (`0094`) split the losses into
the parts the brewer named: what was left in the kettle after the transfer
(trub vs. chiller and hoses), what was left in the fermenter after packaging
(sludge vs. transfer), and a spill with the step it happened at. A spill is
taken out of its step before any average is made, so a boil-over is not
evaporation. The equipment page offers each measured figure that differs from
the typed one with a "Use measured" button; nothing is written to the profile
until the brewer confirms it.

## Database Schema Changes

### Equipment Table
New columns:
- `brewhouse_efficiency` (FLOAT) - Overall brewing efficiency percentage
- `mash_efficiency` (FLOAT) - Mash conversion efficiency percentage

### Batches Table
New column:
- `equipment_id` (INTEGER, FOREIGN KEY) - References equipment.id

## Migration

To apply the database changes:

```bash
cd services/backend
alembic upgrade head
```

This will run migration `0008_add_equipment_enhancements.py`.

## Examples

### Creating a Complete Equipment Profile

```python
equipment = EquipmentProfiles(
    name="3-Vessel Brewery",
    batch_size=20,
    boil_size=30,
    tun_volume=45,
    brewhouse_efficiency=76.0,
    mash_efficiency=86.0,
    evap_rate=12,
    boil_time=60,
    trub_chiller_loss=2.5,
    lauter_deadspace=1.5,
    notes="Standard 3-vessel HERMS system"
)
```

### Batch with Equipment

```python
# Create batch associated with equipment
batch = Batches(
    batch_name="Pale Ale Batch 12",
    recipe_id=recipe.id,
    equipment_id=equipment.id,
    batch_size=20.0,
    brewer="John Brewer",
    brew_date=datetime.now(),
)

# Access equipment from batch
print(f"Using {batch.equipment_profile.name}")
print(f"Expected efficiency: {batch.equipment_profile.brewhouse_efficiency}%")
```

## Best Practices

1. **Set Realistic Efficiency Values**: Track your actual brewhouse efficiency over several batches and use the average.

2. **Update Equipment Profiles**: As you dial in your system, update efficiency values to reflect reality.

3. **Record Volumes on Brew Day**: The planner learns evaporation, trub loss and grain absorption from the volumes you record; typed-in values are only a fallback.

4. **Associate Batches with Equipment**: Always link batches to equipment profiles for better tracking and historical analysis.

## Testing

Comprehensive tests are available:
- Equipment CRUD tests: `tests/test_endpoints/test_equipment_profiles.py`
- Measured-loss tests: `tests/test_modules/test_brew_losses.py`, `tests/test_modules/test_brew_losses_breakdown.py`

Run tests:
```bash
cd services/backend
TESTING=1 pytest tests/test_modules/test_brew_losses.py -v
```
