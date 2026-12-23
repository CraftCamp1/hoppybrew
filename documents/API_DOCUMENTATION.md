# API Documentation

Complete reference for the HoppyBrew REST API.

## Table of Contents

- [Overview](#overview)
- [Base URL](#base-url)
- [Authentication](#authentication)
- [API Explorer](#api-explorer)
- [Common Patterns](#common-patterns)
- [Error Handling](#error-handling)
- [Endpoints by Domain](#endpoints-by-domain)
- [Examples](#examples)
- [Integration Guides](#integration-guides)

---

## Overview

HoppyBrew exposes a comprehensive REST API built with FastAPI. The API provides programmatic access to all brewing management features including recipes, batches, inventory, and external integrations.

**Key Features:**
- 🔍 **OpenAPI/Swagger Documentation**: Interactive API explorer at `/docs`
- ✅ **Type-Safe**: Pydantic models ensure data validation
- 📊 **Well-Organized**: Endpoints grouped by logical domains
- 🏠 **HomeAssistant Integration**: Dedicated endpoints for smart home monitoring
- 🧮 **Brewing Calculators**: Helper endpoints for common brewing calculations

---

## Base URL

Every endpoint lives under `/api` on the same address as the app.

**Docker Compose (the README quick start):**
```
http://localhost:3010/api
```
(or the `HOPPYBREW_PORT` you set, or your reverse proxy's HTTPS address)

**Backend run on its own for development (`uvicorn main:app --port 8000`):**
```
http://localhost:8000/api
```

The examples below use `http://localhost:3010`.

---

## Authentication

Every API route needs a signed-in user, except a short list of public paths:

- `/`, `/health` and `/api/health` (status probes)
- `POST /api/auth/token` (sign in) and `POST /api/auth/logout` (sign out)
- `POST /api/ingest/ispindel`, which checks the device's own token instead
- `GET /api/reauth` (the "Sign in again" bounce for an access proxy)
- the browser's CSP violation reports

Anything else without a valid token answers `401`.

**Getting a token.** Sign in with a username and password as a form post:

```bash
curl -s -X POST http://localhost:3010/api/auth/token \
  -d 'username=admin' --data-urlencode 'password=<your password>'
```

```json
{"access_token": "<the JWT>", "token_type": "bearer"}
```

**Using it.** Scripts and other API clients send the token in a header:

```http
Authorization: Bearer <the JWT>
```

The web app does not hold the token in JavaScript. On sign-in it also gets the
token as an `HttpOnly` cookie, `hoppybrew_session`, and every request that is
not a read (`POST`, `PUT`, `PATCH`, `DELETE`) authenticated by that cookie must
carry the `X-HoppyBrew-CSRF` header, or it is refused with `403`.

A token lasts `ACCESS_TOKEN_EXPIRE_MINUTES` (default 7 days). There is no
refresh token: sign in again when it expires.

**Roles.** Each account has one of three roles:

| Role | May do |
|---|---|
| `viewer` | Read the brewing data (recipes, batches, ingredients, inventory, styles, profiles, fermentation, the dashboard). Changes nothing. |
| `brewer` | Everything a viewer may, plus create, change and delete brewing data, devices, imports and purchasing. |
| `admin` | Everything, including managing users, a few admin-only settings and reading the application log. |

A role that is not allowed answers `403`. Accounts are created by an admin
(under **Users** in the app, or `POST /api/auth/register`); there is no public
sign-up. The first admin is created on the first start, as the
[README](../README.md#quick-start) explains.

See [AUTHENTICATION.md](AUTHENTICATION.md) for the details: password rules,
the session cookie and sign-in throttling.

`AUTH_ENABLED=false` turns all of this off. It exists for development on a
trusted machine only; never use it on a server other people can reach.

---

## API Explorer

HoppyBrew includes an interactive API documentation interface powered by Swagger UI.

**Access the API Explorer:**
```
http://localhost:3010/docs
```

Who may open it depends on the `API_DOCS` setting:

| `API_DOCS` | `/docs`, `/redoc` and `/openapi.json` |
|---|---|
| `signed-in` (default) | Need a sign-in. Sign in to the app first, then open `/docs` in the same browser. |
| `public` | Anybody who can reach the app. |
| `off` | Not served. |

`PRODUCTION=true` turns them off whatever `API_DOCS` says.

**Features:**
- ✅ Try endpoints directly from your browser
- ✅ View request/response schemas
- ✅ See example payloads
- ✅ Generate code snippets

**Alternative Documentation (ReDoc):**
```
http://localhost:3010/redoc
```

---

## Common Patterns

### Request Format

All requests use JSON with UTF-8 encoding:

```http
POST /api/recipes HTTP/1.1
Host: localhost:3010
Authorization: Bearer <token>
Content-Type: application/json

{
  "name": "Pale Ale",
  "batch_size_l": 20,
  "efficiency": 72
}
```

### Response Format

Successful responses return JSON with appropriate HTTP status codes:

```json
{
  "id": "uuid-here",
  "name": "Pale Ale",
  "batch_size_l": 20.0,
  "efficiency": 72.0,
  "created_at": "2025-01-01T12:00:00Z"
}
```

### Pagination

For list endpoints, pagination is handled client-side. Future versions will add:
```
GET /recipes?page=1&per_page=20
```

### Filtering

Many endpoints support query parameters for filtering:
```
GET /hops?alpha_acid_min=10&usage=boil
GET /recipes?style=IPA
GET /batches?status=fermenting
```

---

## Error Handling

The API uses standard HTTP status codes and returns detailed error messages.

### Conventions (#233)

Applied router by router; #233 lists the routers still to do.

- A create answers `201 Created` with the created row.
- A delete answers `204 No Content` with no body. A bulk delete that reports
  what it did (such as `DELETE /beer-styles/bulk-delete`) answers 200 with
  its counts.
- An action that is not a create (scale, import, export, regenerate a token)
  answers 200.
- Resources are plural and kebab-case (`/equipment-profiles`,
  `/style-guidelines`), with no trailing slash, and one path-parameter name
  per resource (`{recipe_id}`, `{batch_id}`, `{profile_id}`).
- A renamed path keeps answering for one release. It says
  `Deprecation: true`, logs `deprecated path <METHOD> <old> called; use
  <METHOD> <new>`, and is not in the OpenAPI document.

### Status Codes

| Code | Meaning | Description |
|------|---------|-------------|
| `200` | OK | Request successful |
| `201` | Created | Resource created successfully |
| `204` | No Content | Request successful, no body returned |
| `400` | Bad Request | Invalid request data |
| `401` | Unauthorized | No token, or an invalid or expired one |
| `403` | Forbidden | The role may not do this, or a cookie-authenticated write without the CSRF header |
| `404` | Not Found | Resource not found |
| `409` | Conflict | Duplicate resource or business rule violation |
| `413` | Content Too Large | The request body or upload is over the limit |
| `422` | Unprocessable Entity | Validation error (Pydantic) |
| `429` | Too Many Requests | Rate limit reached (see below) |
| `500` | Internal Server Error | Server-side error |

### Error Response Format

```json
{
  "detail": "Resource not found"
}
```

**Validation Error (422):**
```json
{
  "detail": [
    {
      "loc": ["body", "batch_size_l"],
      "msg": "value must be greater than 0",
      "type": "value_error.number.not_gt"
    }
  ]
}
```

---

## Endpoints by Domain

### System & Health

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | Service heartbeat |
| `/health` | GET | Health check for monitoring |

### Recipes

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/recipes` | GET | List all recipes |
| `/recipes/{id}` | GET | Get recipe details |
| `/recipes` | POST | Create new recipe (201) |
| `/recipes/{id}` | PUT | Update recipe |
| `/recipes/{id}` | DELETE | Delete recipe (204, no body) |
| `/recipes/{id}/clone` | POST | Clone existing recipe (201) |
| `/recipes/{id}/ingredients/{hops\|fermentables\|miscs\|yeasts}` | POST | Add an ingredient (201) |
| `/recipes/{id}/ingredients/{hops\|fermentables\|miscs\|yeasts}/{ingredient_id}` | DELETE | Remove an ingredient (204, no body) |
| `/recipes/{id}/ingredients/{type}/{ingredient_id}/link` | DELETE | Remove its stock item link (204, no body) |
| `/recipes/{id}/attachments/{attachment_id}` | DELETE | Delete an attachment and its file (204, no body) |

**Recipe Schema:**
```typescript
{
  id: string;
  name: string;
  style_id?: string;
  batch_size_l: number;
  efficiency: number;
  og?: number;  // Original gravity
  fg?: number;  // Final gravity
  abv?: number; // Alcohol by volume
  ibu?: number; // International bitterness units
  srm?: number; // Color (Standard Reference Method)
  hops: Hop[];
  fermentables: Fermentable[];
  yeasts: Yeast[];
  miscs?: Misc[];
}
```

### Batches

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/batches` | GET | List all batches |
| `/batches/{id}` | GET | Get batch details |
| `/batches` | POST | Create new batch (201) |
| `/batches/{id}` | PUT | Update batch |
| `/batches/{id}` | DELETE | Delete batch (204, no body) |
| `/batches/{id}/readings` | POST | Add fermentation reading |
| `/batches/{id}/status` | PUT | Change status (validated) |
| `/batches/{id}/package` | POST | Record kegging or bottling; moves a fermenting batch to conditioning |

**Batch Lifecycle:**
```
planning → brewing → fermenting → conditioning → complete → archived
```

Kegging or bottling is the move from `fermenting` into `conditioning`.
`packaging` is a legacy status: it is still a valid value, but nothing moves
into it.

### Ingredients

#### Hops
```
GET    /inventory/hops              List all hops
GET    /inventory/hops/{id}         Get hop details
POST   /inventory/hops              Add new hop (201)
PUT    /inventory/hops/{id}         Update hop
DELETE /inventory/hops/{id}         Delete hop (204, no body)
```

#### Fermentables
```
GET    /inventory/fermentables      List all fermentables
GET    /inventory/fermentables/{id} Get fermentable details
POST   /inventory/fermentables      Add new fermentable (201)
PUT    /inventory/fermentables/{id} Update fermentable
DELETE /inventory/fermentables/{id} Delete fermentable (204, no body)
```

#### Yeasts
```
GET    /inventory/yeasts            List all yeasts
GET    /inventory/yeasts/{id}       Get yeast details
POST   /inventory/yeasts            Add new yeast (201)
PUT    /inventory/yeasts/{id}       Update yeast
DELETE /inventory/yeasts/{id}       Delete yeast (204, no body)
GET    /inventory/yeasts/{id}/viability Its viability now (read-only)
```

The viability was at `/yeasts/inventory/{id}/viability` until #233. The old
path still answers for one release, with a `Deprecation: true` header and a
warning in the log.

#### Yeast strains and harvests
```
GET    /yeast-strains               List strains (skip, limit, laboratory, yeast_type)
GET    /yeast-strains/{id}          Get a strain
POST   /yeast-strains               Create a strain (201)
PUT    /yeast-strains/{id}          Update a strain
DELETE /yeast-strains/{id}          Delete a strain (204, no body)
GET    /yeast-harvests              List harvests (skip, limit, yeast_strain_id, status)
GET    /yeast-harvests/{id}         Get a harvest
POST   /yeast-harvests              Record a harvest (201)
PUT    /yeast-harvests/{id}         Update a harvest
DELETE /yeast-harvests/{id}         Delete a harvest (204, no body)
GET    /yeast-harvests/{id}/genealogy Its ancestors and descendants
POST   /yeasts/calculate-viability  Calculate a viability (200; creates nothing)
```

#### Miscellaneous
```
GET    /inventory/miscs             List all misc ingredients
GET    /inventory/miscs/{id}        Get misc details
POST   /inventory/miscs             Add new misc (201)
PUT    /inventory/miscs/{id}        Update misc
DELETE /inventory/miscs/{id}        Delete misc (204, no body)
```

### Ingredient Library

The master catalogue, under `/library`. A delete retires the row
(`is_active` false) unless `?hard_delete=true` is given; a supplier is always
retired. Either way it answers 204 with no body.

```
GET    /library/suppliers           List suppliers (active_only, search, skip, limit)
GET    /library/suppliers/{id}      Get a supplier
POST   /library/suppliers           Create a supplier (201)
PUT    /library/suppliers/{id}      Update a supplier
DELETE /library/suppliers/{id}      Retire a supplier (204, no body)
GET    /library/price-history       Price records (ingredient_type, ingredient_id, supplier_id)
POST   /library/price-history       Record a price (201)
GET    /library/{kind}              List (kind: fermentables, hops, yeasts, miscs)
GET    /library/{kind}/{id}         Get one
POST   /library/{kind}              Create one (201)
PUT    /library/{kind}/{id}         Update one
DELETE /library/{kind}/{id}         Retire one, or remove it with ?hard_delete=true (204, no body)
GET    /library/search?q=           Search all four kinds
```

### Ingredient Substitutes

```
GET    /substitutes/groups               List groups (ingredient_type, search)
GET    /substitutes/groups/{id}          Get a group
POST   /substitutes/groups               Create a group, entries included (201)
PUT    /substitutes/groups/{id}          Update a group
DELETE /substitutes/groups/{id}          Delete a group and its entries (204, no body)
GET    /substitutes/groups/{id}/entries  The group's entries
POST   /substitutes/groups/{id}/entries  Add an entry (201)
PUT    /substitutes/entries/{id}         Update an entry
DELETE /substitutes/entries/{id}         Remove an entry (204, no body)
GET    /substitutes/search?query=        Search groups
GET    /substitutes/manufacturers        Every manufacturer named
POST   /substitutes/bulk-import          Import groups with entries (200, with the counts)
```

### Profiles

#### Equipment Profiles
```
GET    /equipment-profiles      List equipment profiles
GET    /equipment-profiles/{id} Get profile details
POST   /equipment-profiles      Create profile (201)
PUT    /equipment-profiles/{id} Update profile
PATCH  /equipment-profiles/{id}/owner Reassign the owner (admin)
DELETE /equipment-profiles/{id} Delete profile (204, no body)
```

Until #233 these were at `/equipment`. The old paths still answer for one
release, with a `Deprecation: true` header and a warning in the log.

#### Mash Profiles
```
GET    /mash-profiles      List mash profiles
GET    /mash-profiles/{id} Get profile details
POST   /mash-profiles      Create profile
PUT    /mash-profiles/{id} Update profile
DELETE /mash-profiles/{id} Delete profile
```

#### Water Profiles
```
GET    /water-profiles      List water profiles
GET    /water-profiles/{id} Get profile details
POST   /water-profiles      Create profile
PUT    /water-profiles/{id} Update profile
DELETE /water-profiles/{id} Delete profile (204, no body)
```

#### Fermentation Profiles
```
GET    /fermentation-profiles      List profiles
GET    /fermentation-profiles/{id} Get profile details
POST   /fermentation-profiles      Create profile
PUT    /fermentation-profiles/{id} Update profile
DELETE /fermentation-profiles/{id} Delete profile
```

### Beer Styles

```
GET    /beer-styles                 List all styles
GET    /beer-styles/{id}            Get style details
POST   /beer-styles                 Create a custom style (201)
DELETE /beer-styles/{id}            Delete a custom style (204, no body)
DELETE /beer-styles/bulk-delete     Delete a source's unused standard styles (200, with the counts)
GET    /style-categories            List style categories
POST   /style-categories            Create a category (201)
DELETE /style-categories/{id}       Delete a category (204, no body)
GET    /style-guideline-sources     List style sources (BJCP)
POST   /style-guideline-sources     Create a source (201)
DELETE /style-guideline-sources/{id} Delete a source (204, no body)
GET    /style-guidelines            The older guideline rows (was /style_guidelines until #233)
POST /refresh-beer-styles           Trigger style database refresh
```

### Calculators

```
POST /calculators/strike-water      Calculate strike water temperature
POST /calculators/abv               Calculate alcohol by volume
POST /calculators/priming-sugar     Calculate priming sugar amounts
POST /calculators/yeast-starter     Calculate yeast starter size
POST /calculators/dilution          Calculate dilution for target gravity
POST /calculators/hop-schedule      Calculate hop schedule with IBU contributions
POST /calculators/hop-substitutions Get hop substitution suggestions
POST /calculators/back-sweeten      Juice to bring a finished cider to a target gravity or ABV
```

All calculators take and return litres, kilograms, grams and degrees Celsius.
Older US-unit fields (`weight_oz`, `batch_size_gal`, `grain_weight_lbs`,
`mash_temp_f`, `grain_temp_f`, `volume_gal`, `current_volume_gal`,
`grain_bill_lbs`, `amount_oz`) were renamed rather than redefined, so a request
in the old shape is a 422. See
`services/backend/docs/CALCULATORS.md` for the full field table.

### HomeAssistant Integration

```
GET /homeassistant/batches          List batches for HA sensors
GET /homeassistant/batches/{id}     Get batch sensor data
GET /homeassistant/summary          Get brewery summary
```

**HomeAssistant Response Format:**
```json
{
  "batch_id": "uuid",
  "batch_name": "Pale Ale #3",
  "status": "fermenting",
  "status_icon": "mdi:fermentation",
  "days_in_fermenter": 5,
  "current_gravity": 1.015,
  "target_gravity": 1.012,
  "gravity_delta": 0.003,
  "temperature_c": 19.5,
  "temperature_alerts": []
}
```

### Devices

```
GET    /devices           List connected devices
GET    /devices/{id}      Get device details
POST   /devices           Register new device
PUT    /devices/{id}      Update device
DELETE /devices/{id}      Remove device (204, no body)
```

### Batch notes

The notes on a batch's fermentation timeline.

```
GET    /batches/{id}/annotations                  Every note, oldest first
POST   /batches/{id}/annotations                  Add a note (201)
PUT    /batches/{id}/annotations/{annotation_id}  Change a note
DELETE /batches/{id}/annotations/{annotation_id}  Delete a note; one of HoppyBrew's own is hidden instead (204, no body)
```

### Tastings

The dated tastings of a batch. The batch's own `taste_notes`, `taste_rating` and
`taste_flavours` are a copy of the latest one.

```
GET    /batches/{id}/tastings               Every tasting, the latest first; one without a date is last
POST   /batches/{id}/tastings               Add a tasting (201); dated now when tasted_at is left out
PUT    /batches/{id}/tastings/{tasting_id}  Change the keys that are sent
DELETE /batches/{id}/tastings/{tasting_id}  Delete a tasting (204, no body)
```

### Tasting Journal

Drinks that are not a batch, with photos. Any active user may use it, and has
only their own entries; somebody else's is a 404. The ids are UUIDs that the
client makes: saving the same thing twice is harmless. More in
[docs/tasting-journal.md](../docs/tasting-journal.md).

```
GET    /journal/entries                               My entries with their photos, the latest first (trip, skip, limit)
PUT    /journal/entries/{entry_id}                    Add an entry, or change the keys that are sent
PATCH  /journal/entries/{entry_id}                    Change an entry; 404 when it is gone
DELETE /journal/entries/{entry_id}                    Delete it with its photos (204, no body)
PUT    /journal/entries/{entry_id}/photos/{photo_id}  Add a photo: multipart with file, kind and, to make the entry in the same step, entry (JSON)
PATCH  /journal/photos/{photo_id}                     Say what a photo shows: bottle, label, tap_list or other
DELETE /journal/photos/{photo_id}                     Delete a photo (204, no body)
GET    /journal/photos/{photo_id}/picture             The photo, a JPEG; /thumb for a small one
POST   /journal/photos/{photo_id}/read                What is printed on it, read by the AI, as suggestions; an event stream, saves nothing
GET    /journal/export                                Everything, or one trip, as a zip: CSV, JSON and the photos
```

Every one of them takes `for_user`, the account the client means. If another one
is signed in, the answer is a 412 and nothing is read or changed.

### Logs

```
GET /logs                  The application log file, as {"log_content": "..."} (admin only)
```

---

## Examples

The examples expect a token in `$TOKEN` (see [Authentication](#authentication)):

```bash
TOKEN=$(curl -s -X POST http://localhost:3010/api/auth/token \
  -d 'username=admin' --data-urlencode 'password=<your password>' | jq -r .access_token)
```

### Creating a Recipe

```bash
curl -X POST http://localhost:3010/api/recipes \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Citra Pale Ale",
    "style_id": "18B",
    "batch_size_l": 20,
    "efficiency": 72,
    "fermentables": [
      {
        "fermentable_id": "pale-malt-2-row",
        "amount_kg": 4.5,
        "lovibond": 2
      },
      {
        "fermentable_id": "caramel-20",
        "amount_kg": 0.5,
        "lovibond": 20
      }
    ],
    "hops": [
      {
        "hop_id": "citra",
        "amount_g": 25,
        "alpha_acid": 12.5,
        "time_min": 60,
        "usage": "boil"
      },
      {
        "hop_id": "citra",
        "amount_g": 50,
        "alpha_acid": 12.5,
        "time_min": 0,
        "usage": "whirlpool"
      }
    ],
    "yeasts": [
      {
        "yeast_id": "us-05",
        "attenuation": 77,
        "temperature_min": 15,
        "temperature_max": 22
      }
    ]
  }'
```

### Starting a Batch

```bash
curl -X POST http://localhost:3010/api/batches \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "recipe_id": "recipe-uuid-here",
    "batch_number": "2025-001",
    "brew_date": "2025-01-15",
    "status": "planning"
  }'
```

### Recording Fermentation Reading

```bash
curl -X POST http://localhost:3010/api/batches/{batch_id}/readings \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "gravity": 1.015,
    "temperature_c": 19.5,
    "ph": 4.2,
    "notes": "Fermentation progressing well"
  }'
```

### Calculating ABV

```bash
curl -X POST http://localhost:3010/api/calculators/abv \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "og": 1.052,
    "fg": 1.012
  }'
```

**Response:**
```json
{
  "abv": 5.25,
  "attenuation": 76.92
}
```

### Hop Schedule Optimizer

Calculate IBU contributions and utilization for each hop addition in a recipe.

**Request:**
```bash
curl -X POST http://localhost:3010/api/calculators/hop-schedule \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "hops": [
      {
        "name": "Magnum",
        "alpha_acid": 12.0,
        "amount_g": 28.0,
        "time_min": 60.0,
        "type": "Bittering",
        "form": "Pellet"
      },
      {
        "name": "Cascade",
        "alpha_acid": 5.5,
        "amount_g": 28.0,
        "time_min": 15.0,
        "type": "Aroma",
        "form": "Pellet"
      }
    ],
    "batch_size_l": 20.0,
    "boil_gravity": 1.050
  }'
```

**Response:**
```json
{
  "total_ibu": 47.6,
  "hop_contributions": [
    {
      "name": "Magnum",
      "time_min": 60.0,
      "amount_g": 28.0,
      "ibu": 38.8,
      "utilization": 23.1,
      "type": "Bittering",
      "form": "Pellet"
    },
    {
      "name": "Cascade",
      "time_min": 15.0,
      "amount_g": 28.0,
      "ibu": 8.8,
      "utilization": 11.4,
      "type": "Aroma",
      "form": "Pellet"
    }
  ]
}
```

### Hop Substitutions

Get suggestions for alternative hop varieties with similarity scores.

**Request:**
```bash
curl -X POST http://localhost:3010/api/calculators/hop-substitutions \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "hop_name": "Cascade",
    "alpha_acid": 5.5
  }'
```

**Response:**
```json
{
  "original_hop": "Cascade",
  "substitutes": [
    {
      "name": "Centennial",
      "alpha_acid_range": "9-12%",
      "similarity_score": 85.0,
      "characteristics": "Citrus, floral, pine",
      "origin": "USA"
    },
    {
      "name": "Amarillo",
      "alpha_acid_range": "8-11%",
      "similarity_score": 78.0,
      "characteristics": "Orange, grapefruit, floral",
      "origin": "USA"
    },
    {
      "name": "Citra",
      "alpha_acid_range": "11-13%",
      "similarity_score": 72.0,
      "characteristics": "Tropical fruit, citrus, passion fruit",
      "origin": "USA"
    }
  ]
}
```

**Features:**
- Uses Tinseth formula for IBU calculation
- Provides individual hop utilization percentages
- Comprehensive hop database with 16 varieties
- Similarity scoring based on flavor profiles and characteristics
- Case-insensitive hop name matching

---

## Integration Guides

### HomeAssistant REST Sensors

The Home Assistant endpoints are off by default. Set
`HOPPYBREW_HOME_ASSISTANT=true` in `.env` and restart the app to turn them on.
Like the rest of the API they need a token; a `viewer` account is enough. See
[HOMEASSISTANT_INTEGRATION.md](features/HOMEASSISTANT_INTEGRATION.md).

Add these sensors to your `configuration.yaml`:

```yaml
sensor:
  # Brewery Summary
  - platform: rest
    name: "Brewery Summary"
    resource: http://your-hoppybrew-host:3010/api/homeassistant/summary
    headers:
      Authorization: !secret hoppybrew_auth_header
    value_template: "{{ value_json.active_batches }}"
    json_attributes:
      - total_recipes
      - batches_fermenting
      - batches_conditioning
      - inventory_items
    
  # Active Batch Monitoring
  - platform: rest
    name: "Current Batch"
    resource: http://your-hoppybrew-host:3010/api/homeassistant/batches/{batch_id}
    headers:
      Authorization: !secret hoppybrew_auth_header
    value_template: "{{ value_json.status }}"
    json_attributes:
      - batch_name
      - days_in_fermenter
      - current_gravity
      - target_gravity
      - temperature_c
    scan_interval: 300  # Update every 5 minutes
```

### Python Client Example

```python
import requests

class HoppyBrewClient:
    def __init__(self, username, password, base_url="http://localhost:3010/api"):
        self.base_url = base_url
        self.session = requests.Session()
        response = self.session.post(
            f"{self.base_url}/auth/token",
            data={"username": username, "password": password},
        )
        response.raise_for_status()
        token = response.json()["access_token"]
        self.session.headers["Authorization"] = f"Bearer {token}"
        
    def get_recipes(self):
        response = self.session.get(f"{self.base_url}/recipes")
        response.raise_for_status()
        return response.json()
        
    def create_batch(self, recipe_id, batch_data):
        response = self.session.post(
            f"{self.base_url}/batches",
            json={"recipe_id": recipe_id, **batch_data}
        )
        response.raise_for_status()
        return response.json()
        
# Usage
client = HoppyBrewClient("admin", "<your password>")
recipes = client.get_recipes()
print(f"Found {len(recipes)} recipes")
```

### JavaScript/TypeScript Client

```typescript
class HoppyBrewAPI {
  constructor(private token: string, private baseURL = 'http://localhost:3010/api') {}
  
  async getRecipes() {
    const response = await fetch(`${this.baseURL}/recipes`, {
      headers: { Authorization: `Bearer ${this.token}` }
    });
    if (!response.ok) throw new Error('Failed to fetch recipes');
    return response.json();
  }
  
  async createBatch(recipeId: string, batchData: any) {
    const response = await fetch(`${this.baseURL}/batches`, {
      method: 'POST',
      headers: {
        Authorization: `Bearer ${this.token}`,
        'Content-Type': 'application/json'
      },
      body: JSON.stringify({ recipe_id: recipeId, ...batchData })
    });
    if (!response.ok) throw new Error('Failed to create batch');
    return response.json();
  }
}

// Usage
// token: the access_token from POST /api/auth/token
const api = new HoppyBrewAPI(token);
const recipes = await api.getRecipes();
console.log(`Found ${recipes.length} recipes`);
```

---

## Rate Limiting

Requests are rate-limited per client address (the `X-Forwarded-For` address
behind a proxy). Over the limit, the answer is `429`. The defaults, all
changeable in `.env` (see [`.env.example`](../.env.example)):

| Setting | Default | Applies to |
|---|---|---|
| `RATE_LIMIT_DEFAULT` | `300/minute` | Every request |
| `RATE_LIMIT_AUTH` | `10/minute` | Sign-in and creating accounts |
| `RATE_LIMIT_DEVICE_INGEST` | `30/minute` | `POST /api/ingest/ispindel` |

`RATE_LIMIT_ENABLED=false` turns rate limiting off.

---

## Versioning

The API has the same version as the app. `GET /health` (public) answers with
it:

```json
{
  "status": "ok",
  "detail": "...",
  "version": "2.1.0",
  "revision": "<git commit>"
}
```

**Versioning Strategy:**
- Breaking changes will be communicated via CHANGELOG
- Major version increments for breaking API changes
- Backwards compatibility maintained within major versions

---

## Additional Resources

- 📚 Interactive API docs at `/docs` on your HoppyBrew address - try endpoints in your browser
- 🔐 [Authentication](AUTHENTICATION.md) - sign-in, roles and the session cookie
- 📖 [Wiki](../wiki/Home.md) - Architecture and guides
- 🏠 [HomeAssistant Config Example](../homeassistant_config_example.yaml)
- 🐛 [Report API Issues](https://github.com/hoppybrew/hoppybrew/issues)
- 💬 [Discussions](https://github.com/hoppybrew/hoppybrew/discussions)

---

## Support

Having trouble with the API?

1. Check the interactive documentation at `/docs`
2. Review [common issues](../wiki/Troubleshooting.md)
3. Search [existing issues](https://github.com/hoppybrew/hoppybrew/issues)
4. Open a [new issue](https://github.com/hoppybrew/hoppybrew/issues/new)
