# Batch Status Workflow System - Usage Guide

## Overview

The batch status workflow system provides a complete tracking mechanism for brewing batches through their lifecycle from planning to completion.

## Backend API Endpoints

### 1. Update Batch Status
**Endpoint**: `PUT /batches/{id}/status`

Updates the batch status with state machine validation. Only valid transitions are allowed.

**Request Body**:
```json
{
  "status": "brewing",
  "notes": "Started brew day at 8am"
}
```

**Response**: Returns the updated batch object

**Error Codes**:
- 404: Batch not found
- 400: Invalid status or invalid transition

### 2. Get Workflow History
**Endpoint**: `GET /batches/{id}/workflow`

Returns the complete workflow history for a batch in reverse chronological order.

**Response**:
```json
[
  {
    "id": 1,
    "batch_id": 11,
    "from_status": "planning",
    "to_status": "brewing",
    "changed_at": "2024-03-21T08:00:00Z",
    "notes": "Started brew day"
  }
]
```

### 3. Get Valid Transitions
**Endpoint**: `GET /batches/{id}/status/transitions`

Returns the valid status transitions for a batch's current status.

**Response**:
```json
{
  "current_status": "planning",
  "valid_transitions": ["brewing", "archived"]
}
```

### 4. Record Packaging
**Endpoint**: `POST /batches/{id}/package`

Kegging or bottling is the step from fermenting into conditioning. This
endpoint writes the packaging record (date, kegs or bottles, volume,
gravities, carbonation, ready-to-drink date) in one transaction:

- for a **fermenting** batch it also moves the batch to `conditioning`, writes
  a history row and starts conditioning on the packaging date;
- for a **conditioning** batch it records how it was packaged and keeps
  the status. Use it when the batch was moved on with the plain status change.

Any other status is a 400. Devices still assigned to the batch are unassigned.
The answer's `warnings` are notes, never a refusal: a missing FG, for example,
or for a cider that a fermentable sweetener can ferment again.

A kegged batch may list its kegs one by one (`kegs`: each with `size_l` and
`volume_l`, and an optional `label`). The packaged volume is then their sum;
for kegs and bottles together it stays the typed total, which must be at
least what the kegs hold. Leaving `kegs` out keeps the kegs already listed,
an empty list removes them, and bottles have none.

## State Machine

The phases are Planning, Brewing, Fermenting, Conditioning and Complete.
The workflow enforces these transitions (moves back are allowed too):

```
Planning → Brewing, Archived
Brewing → Planning, Fermenting, Archived
Fermenting → Planning, Brewing, Conditioning, Archived
Conditioning → Planning, Brewing, Fermenting, Complete, Archived
Complete → Conditioning, Archived
Archived → (terminal state, no transitions)
```

The statuses are the same for a beer and a cider. A cider's `brewing` phase
is shown as "Must", and its optional steps (treat must, stabilise,
back-sweeten) are records of `/batches/{id}/steps`, not statuses; see
[docs/beverage-types.md](../docs/beverage-types.md).

A move to Complete needs a packaging record. `packaging` is a legacy status:
nothing moves into it, and a batch still in it can move to Conditioning,
Complete, Planning or Archived. Migration 0096 moved every such batch to
Conditioning.

## Batch Page

The batch page shows one page per phase:

- **Fermentation**: the trend and the fermentation plan (dry hop and cold
  crash steps included), with **Keg or bottle it** (records the packaging and
  moves the batch on) and **Move to conditioning** (moves it now, record
  later). To record a move to secondary, add a timeline note (an action) or a
  "Secondary" step in the fermentation plan.
- **Conditioning**: one header (the day, kegs or bottles, the target, the
  latest reading, the estimated carbonation, **Add reading** and **Finish**)
  and one view at a time. **Trend** charts the temperature and pressure typed
  in since packaging with the estimated carbonation curve; **Readings** and
  **Notes** list those since conditioning started; **Setup** holds the
  packaging record, for kegs the carbonation guide, for bottles the priming
  record and when to test a bottle, and the dates and notes. With no
  packaging record yet, Setup asks "How did you package it? Kegs / Bottles".
  The carbonation figures are an estimate, and are marked as one. When the
  packaging record lists its kegs, the header draws one keg per keg and the
  Trend one curve per fill level: a keg with less in it carbonates sooner.
- **Complete**: the results, the packaging record and the tasting notes.

## Composable Usage

### useBatches Composable

```typescript
import { useBatches } from '@/composables/useBatches'

const { updateStatus, fetchWorkflowHistory, fetchValidTransitions } = useBatches()

// Update batch status
const result = await updateStatus(batchId, {
  status: 'brewing',
  notes: 'Started brew day'
})

// Get workflow history
const history = await fetchWorkflowHistory(batchId)

// Get valid transitions
const transitions = await fetchValidTransitions(batchId)
```

## Batch List

### Filter Batches by Status

The batch list page has been updated with filters for all status values:
- Planning
- Brewing
- Fermenting
- Conditioning (a legacy `packaging` batch is counted here)
- Complete
- Archived

## Database Schema

### batch_workflow_history Table

```sql
CREATE TABLE batch_workflow_history (
    id INTEGER PRIMARY KEY,
    batch_id INTEGER NOT NULL REFERENCES batches(id) ON DELETE CASCADE,
    from_status VARCHAR(50),
    to_status VARCHAR(50) NOT NULL,
    changed_at TIMESTAMP NOT NULL,
    notes TEXT
);

CREATE INDEX ix_batch_workflow_history_batch_id ON batch_workflow_history(batch_id);
CREATE INDEX ix_batch_workflow_history_changed_at ON batch_workflow_history(changed_at);
```

## Testing

All backend functionality is covered by comprehensive tests in `services/backend/tests/test_endpoints/test_batch_workflow.py`:

- Status transition validation
- Workflow history tracking
- Valid transitions lookup
- Error handling
- Complete workflow sequences

Run tests with:
```bash
pytest services/backend/tests/test_endpoints/test_batch_workflow.py -v
```

## Migration

To apply the new database schema, run:
```bash
alembic upgrade head
```

This will create the `batch_workflow_history` table and update the batch status field.
