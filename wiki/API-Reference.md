# API Reference

The FastAPI backend exposes a consistent REST surface across recipes, batches, inventory, references, and integrations. Every router is tagged so the OpenAPI UI (`/docs`) mirrors the structure in `api/router.py`.

- **Base URL**: `http://localhost:3010/api` with the Docker Compose setup, or `http://localhost:8000/api` when you run the backend on its own for development. Every endpoint lives under `/api`; only `/`, `/health` and the API docs (`/docs`, `/redoc`, `/openapi.json`) are served at the root.
- **Content type**: `application/json; charset=utf-8`
- **Authentication**: every route needs a signed-in user except sign-in (`POST /api/auth/token`), sign-out, the health probes and the device ingest (`POST /api/ingest/ispindel`, which checks a per-device token). Send the token as `Authorization: Bearer <token>`; the web app uses an `HttpOnly` session cookie plus the `X-HoppyBrew-CSRF` header on writes. Without a valid token the answer is `401`.
- **Roles**: `viewer` reads the brewing data, `brewer` also changes it, `admin` also manages users and reads the log. A role that may not do something gets `403`. See [AUTHENTICATION.md](../documents/AUTHENTICATION.md).
- **API docs**: `/docs` and `/redoc` need a sign-in by default (`API_DOCS=signed-in`): sign in to the app, then open `/docs` in the same browser. `API_DOCS=public` opens them to anybody; `API_DOCS=off` or `PRODUCTION=true` turns them off.
- **Schemas**: Pydantic models live under `services/backend/Database/Schemas`. They define the fields returned by each endpoint.

## Request Flow

Typical workflow:

1. Frontend composable calls the matching router (`useRecipes`, `useBatches`, etc.).
2. Request hits the APIRouter tag (e.g., `recipes`) and is validated against the schema module.
3. Database session performs work via SQLAlchemy models under `Database/Models`.
4. Response is serialized back to the UI or an integration (HomeAssistant, ISpindel, etc.).

## Domain Surface Area

| Domain | Endpoints (HTTP verbs) | Notes |
| --- | --- | --- |
| Recipes (`/recipes`) | `GET /recipes`, `GET /recipes/{id}`, `POST /recipes`, `PUT /recipes/{id}`, `DELETE /recipes/{id}` | CRUD plus clone-from-template, integrated fermentable/hop/yeast lists. `beverage_type` (`beer` or `cider`) is set on create and fixed after; `GET /recipes?beverage_type=` filters |
| Shared recipes (`/shared-recipes`) | `GET /shared-recipes` (`search`, `beverage_type`, `style`, `sort`), `GET /shared-recipes/{slug}`, `POST /shared-recipes/{slug}/copy`, `POST /recipes/{id}/share` | The public recipe collection, read through the server and cached. `copy` makes an ordinary recipe owned by the caller. `share` answers with what sharing would publish and sends nothing. See [shared recipes](../docs/shared-recipes.md) |
| Make it mine (`/recipes/{id}/make-it-mine`) | `GET`, `POST`, `POST /recipes/{id}/make-it-mine/figures` | `GET` answers what a beer recipe needs, what can replace it, which shops in the catalogue sell it (in euros) and what is in stock. `figures` works out OG, FG, ABV, IBU and colour of a version and stores nothing. `POST` saves the version as a new recipe with `made_from`, and its shopping list, both or neither; it needs a brewer or admin. 409 for a cider or a brewed copy. What a shop charges for a parcel is `delivery` on `PUT /suppliers/{id}`. See [Make it mine](../docs/make-it-mine.md) |
| AI chat (`/ai`) | `GET /ai/status`, `POST /ai/chat`, `POST /ai/chats/{id}/stop`, `GET`/`DELETE /ai/chats`, `GET`/`DELETE /ai/chats/{id}`, `POST /ai/proposals/{id}/accept`, `POST /ai/proposals/{id}/dismiss`, `PUT`/`DELETE /ai/photo-consent`; admin: `GET`/`PUT /ai/admin/settings`, `GET /ai/admin/models`, `POST /ai/admin/test` | Optional and off by default: until an admin switches it on, all but `status` and the admin routes answer 404. `POST /ai/chat` answers with an event stream. `accept` needs a brewer or admin. `photo-consent` is the caller's yes to send Tasting Journal photos to the `provider` that `status` names; 409 when that changed. See [AI chat](../docs/ai-chat.md) |
| Batches (`/batches`) | Fetch all/by id, create, update status, record packaging (`POST /batches/{id}/package`), delete | Tracks the phases planning → brewing → fermenting → conditioning → complete, with gravity readings. Kegging or bottling is the move from fermenting into conditioning; on a conditioning batch the package call records how it was packaged without moving it. A batch takes its recipe's `beverage_type`; `GET /batches?beverage_type=` filters |
| Batch steps (`/batches/{id}/steps`) | `GET`, `POST`, `DELETE /batches/{id}/steps/{step_id}` | The process steps of a drink whose steps are data: a cider's must, its treatment, the pitch, stabilising and back-sweetening. See [beverage types](../docs/beverage-types.md) |
| Tastings (`/batches/{id}/tastings`) | `GET`, `POST`, `PUT`/`DELETE /batches/{id}/tastings/{tasting_id}` | The dated tastings of a batch, the latest first: `tasted_at`, `rating` (1 to 100), `notes` and `flavours` (`[{"key", "strength"}]`). Left out of a `POST`, `tasted_at` is now; null means not known. `PUT` changes the keys that are sent. `taste_*` on the batch is a copy of the latest; a `PUT /batches/{id}` with those changes the latest tasting. See [the flavour wheel](../docs/flavour-wheel.md) |
| Tasting Journal (`/journal`) | `GET /journal/entries` (`trip`, `skip`, `limit`), `PUT`/`PATCH`/`DELETE /journal/entries/{uuid}`, `PUT /journal/entries/{uuid}/photos/{uuid}`, `PATCH`/`DELETE /journal/photos/{uuid}`, `GET /journal/photos/{uuid}/picture` or `/thumb`, `POST /journal/photos/{uuid}/read`, `GET /journal/export` | Drinks that are not a batch, with photos. Any active user, viewers too; everybody has only their own, and another's is a 404. The client makes the UUIDs, so sending the same thing twice is harmless. With `for_user`, another account being signed in is a 412. `read` sends the photo to the AI provider and answers with an event stream: suggestions, nothing is saved. 428 without the caller's consent, 429 at the daily limit, 404 when the AI is off. See [the Tasting Journal](../docs/tasting-journal.md) |
| Ingredients (`/hops`, `/fermentables`, `/yeasts`, `/miscs`) | Standard CRUD plus search filters | Values normalized to metric units (grams, liters, °C) with conversion helpers |
| Inventory (`/inventory`) | Derived from ingredient tables; use `/inventory/{id}` operations | Inventory rows reference the ingredient-specific IDs; see [Database Schema](Database-Schema.md) |
| Profiles (`/mash-profiles`, `/fermentation-profiles`, `/equipment-profiles`, `/water-profiles`) | Manage process templates | Each profile endpoint ensures dependent steps (mash steps, fermentation stages) stay consistent |
| References (`/style-guideline-sources`, `/beer-styles`, `/style-categories`) | Manage BJCP sources, categories, and individual styles | Supports bulk refresh via `/refresh-beer-styles` background task |
| Devices (`/devices`) | CRUD for hydrometers such as the iSpindel | Readings arrive at `POST /ingest/ispindel` with the device's token |
| Logs & Health (`/logs`, `/health`) | Log file access plus heartbeat | `GET /logs` answers the whole application log file as `{"log_content": ...}`, admin only |
| HomeAssistant (`/homeassistant/batches`, `/homeassistant/batches/{id}`, `/homeassistant/summary`) | REST sensor payloads and brewery summaries | Off unless `HOPPYBREW_HOME_ASSISTANT=true`; output matches the `HomeAssistantBatchSensor` and `HomeAssistantSummary` schemas |

> 📚 **Complete catalogue** – The interactive docs at `/docs` list every path, method and schema. [API_DOCUMENTATION.md](../documents/API_DOCUMENTATION.md) has a longer written reference.

## Usage Examples

Get a token first:

```bash
TOKEN=$(curl -s -X POST http://localhost:3010/api/auth/token \
  -d 'username=admin' --data-urlencode 'password=<your password>' | jq -r .access_token)
```

### Recipes

```bash
curl -X POST http://localhost:3010/api/recipes \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
        "name": "Citra Pale Ale",
        "style_id": "uuid",
        "batch_size_l": 20,
        "efficiency": 72,
        "hops": [...],
        "fermentables": [...],
        "yeast_id": "uuid"
      }'
```

### Inventory Lookups

```bash
curl -H "Authorization: Bearer $TOKEN" "http://localhost:3010/api/hops?alpha_acid_min=10&usage=boil"
```

### HomeAssistant REST Sensor

```yaml
sensor:
  - platform: rest
    resource: https://your-host/api/homeassistant/summary
    headers:
      Authorization: !secret hoppybrew_auth_header   # "Bearer <token>"
    name: HoppyBrew Brewery Summary
    value_template: "{{ value_json.active_batches }}"
```

## Versioning & Compatibility

- The API has the same version as the app; `GET /health` reports it. Breaking changes are listed in the [changelog](../CHANGELOG.md).
- API responses return `200/201/204` for success, `401` without a valid token, `403` for a role that may not do this, `404` for missing entities, `409` for duplicates or a broken rule, `422` for validation errors and `429` when rate-limited.
- Pagination is currently basic (managed client-side). Future work adds explicit `limit/offset` parameters to heavy listings.

## Testing Strategy

- `services/backend/tests/test_endpoints` covers every router, including HomeAssistant-specific serialization.
- Contract fidelity is enforced by Pydantic models; add tests when evolving schemas (e.g., new mash step attributes).
- Contract-first development is encouraged: update PlantUML sequence diagrams + this page when altering flows.

## Integrations

| Integration | Endpoints | Description |
| --- | --- | --- |
| **HomeAssistant REST sensors** | `/homeassistant/batches`, `/homeassistant/batches/{id}`, `/homeassistant/summary` | Provides derived fields (`status_icon`, `gravity_delta`, `temperature_alerts`) for dashboards. Example configs live in `homeassistant_config_example.yaml`. |
| **iSpindel** | `POST /ingest/ispindel` | The stock firmware's HTTP mode, with a per-device token shown once under **Settings > External Devices**. Readings go to the batch the device is assigned to. See [DEVICE_INGEST.md](../documents/features/DEVICE_INGEST.md). |
| **Brewfather** | `POST /imports/brewfather` (brewer or admin) | Imports Brewfather's "Export all" JSON, as **Tools > Brewfather Import** does. A device can also forward its readings on to Brewfather. |

When exposing new resources, remember to:

1. Add router + schema modules.
2. Add tests under `services/backend/tests/test_endpoints`, including who may call it (see `tests/test_authz_viewer_reads.py`).
3. Create/refresh fitting PlantUML diagrams in `docs/diagrams/plantuml` and re-run `scripts/render_plantuml_diagrams.py`.
