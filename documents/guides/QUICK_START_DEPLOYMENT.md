# Quick Start: Deploy & Test Scraper System (Updated)

## Latest Changes
- ✅ Phase 3: Scraper orchestration complete
- ✅ Phase 4: Product matching system added
- 🆕 Migration 0010: Product matching fields

## Deployment Steps

### Step 1: Pull Latest Code
```bash
cd /path/to/HoppyBrew
git pull origin main
```

### Step 2: Deploy on the server

```bash
# SSH or web console
cd /path/to/hoppybrew

# Pull latest code
git pull origin main

# Install new dependencies
docker-compose exec backend pip install fuzzywuzzy python-Levenshtein

# Apply migrations (0009 + 0010)
docker-compose exec backend alembic upgrade head

# Verify
docker-compose exec backend alembic current

# Restart
docker-compose restart backend
```

### Step 3: Verify Deployment
```bash
# Check tables
docker-compose exec postgres psql -U hoppybrew -d hoppybrew -c "\dt supplier*"

# Expected: 4 tables
# - suppliers
# - scraper_configurations  
# - supplier_products (with NEW matching fields)
# - scraper_logs

# Sign in for a token. With AUTH_ENABLED on, every other /api request needs
# it and answers 401 without it; with auth off the header is ignored. Use a
# brewer or admin account: the supplier routes answer a viewer with 403.
read -rp "Username: " HB_USER
read -rsp "Password: " HB_PASS; echo
TOKEN=$(curl -s -X POST http://localhost:8000/api/auth/token \
  --data-urlencode "username=$HB_USER" --data-urlencode "password=$HB_PASS" \
  | python3 -c 'import json, sys; print(json.load(sys.stdin)["access_token"])')
unset HB_PASS
AUTH="Authorization: Bearer $TOKEN"

# Test API
curl -H "$AUTH" http://localhost:8000/api/suppliers
```

The token lasts a limited time (`ACCESS_TOKEN_EXPIRE_MINUTES`); when a request
answers 401 again, sign in again. The examples below reuse `$AUTH` from this
step.

---

## Testing the System

### Test 2: Product Matching
```bash
# Get unmatched products
curl -H "$AUTH" http://localhost:8000/api/suppliers/1/products/unmatched

# Match a specific product
curl -X POST -H "$AUTH" http://localhost:8000/api/suppliers/1/products/1/match

# Match all products (links matches of 90% confidence or more)
curl -X POST -H "$AUTH" http://localhost:8000/api/suppliers/1/match-all

# The threshold is the query parameter auto_link_threshold (0-100, default 90);
# the route reads no request body
curl -X POST -H "$AUTH" "http://localhost:8000/api/suppliers/1/match-all?auto_link_threshold=85"
```

### Test 3: Manual Linking
```bash
# Link a product to a library item
curl -X POST http://localhost:8000/api/suppliers/1/products/1/link \
  -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"match_type":"fermentable","match_id":5,"confidence":95.0}'

# Unlink a product
curl -X DELETE -H "$AUTH" http://localhost:8000/api/suppliers/1/products/1/link
```

---

## What's New in Phase 4

### Product Matching Features
✅ **Fuzzy string matching** - Intelligently matches product names  
✅ **Auto-linking** - Products with >90% confidence auto-link  
✅ **Manual review** - 60-90% confidence requires approval  
✅ **Multi-type support** - Matches fermentables, hops, yeasts, adjuncts  
✅ **Batch matching** - Process all products at once  

### New API Endpoints
- `POST /suppliers/{id}/products/{pid}/match` - Find matches
- `POST /suppliers/{id}/products/{pid}/link` - Manual link
- `DELETE /suppliers/{id}/products/{pid}/link` - Unlink
- `GET /suppliers/{id}/products/unmatched` - List unmatched
- `POST /suppliers/{id}/match-all` - Batch match (`?auto_link_threshold=` 0-100, default 90: the confidence from which a match is linked without review)

### Database Fields
- `matched_item_type` - Library item type  
- `matched_item_id` - Library item ID  
- `match_confidence` - Similarity score (0-100%)  
- `matched_at` - When matched  
- `manually_reviewed` - Manual vs auto

---

## Troubleshooting

### Migration fails
```bash
# Check logs
docker-compose logs backend | tail -50

# Verify database connection
docker-compose exec postgres psql -U hoppybrew -d hoppybrew -c "SELECT version();"
```

### API not responding
```bash
# Restart services
docker-compose restart backend

# Check status
docker-compose ps
```

### Tables not created
```bash
# Check migration version
docker-compose exec backend alembic current

# List all tables
docker-compose exec postgres psql -U hoppybrew -d hoppybrew -c "\dt"
```

---

## Rollback (if needed)

```bash
cd /path/to/hoppybrew
docker-compose exec -T postgres psql -U hoppybrew hoppybrew < backup_YYYYMMDD.sql
docker-compose exec backend alembic downgrade -1
docker-compose restart
```

---

## What Gets Deployed

- **4 new database tables:**
  - `suppliers` - Supplier information
  - `scraper_configurations` - Scraper settings
  - `supplier_products` - Scraped products
  - `scraper_logs` - Scraping history

- **20 new API endpoints:**
  - `/api/suppliers` - CRUD operations
  - `/api/suppliers/{id}/scrape` - Trigger scraping
  - `/api/suppliers/{id}/products` - View products
  - `/api/suppliers/{id}/logs` - View logs

- **Background services:**
  - ScraperOrchestrator (coordinating)
  - Rate limiting & robots.txt compliance

---

## Next Steps

1. **Create your first supplier** (a shop you buy from)
2. **Trigger a test scrape** (limited to 2 pages)
3. **View scraped products** in database
4. **Review scraper logs** for statistics
5. **Implement product matching** (Phase 4)
6. **Build admin UI** (Phase 5)
7. **Add more scrapers** (Phase 6)

---

**Status:** Ready to deploy ✅  
**Risk:** Low (new feature, isolated tables)  
**Time:** ~5 minutes  
**Rollback:** Available ✅
