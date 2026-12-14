# HoppyBrew Testing Strategy & Coverage Analysis
**Last reviewed**: 2026-07-02  
**Status**: Living document — current-state sections reflect the repo as measured on the review date

> Do not pin "current PR/branch" state here. This file describes the testing
> approach and standing gaps; volatile status belongs in issues/PRs.

---

## Executive Summary

**Current Testing State**:
- ✅ Backend: ~66 pytest files covering API endpoints, modules, seeds, auth, and rate limiting
- ✅ Frontend: 16 Vitest unit/component specs plus 11 Playwright e2e specs, and
  a Playwright route smoke sweep over the built app (#364)
- ✅ Backend suite runs green on in-memory SQLite (StaticPool) — the old
  "attempt to write a readonly database" error is long solved
- ✅ CI enforces tests on every PR via `.github/workflows/pr-validation.yml`
  (backend pytest with a 70% coverage floor; frontend unit tests + build)
- 📊 Backend line coverage ~73% (CI floor: 70%)

**Priority Actions**:
1. 🔴 **HIGH**: Cover the routers that still lack dedicated endpoint tests
   (see §4) — suppliers, supplier_products, mash_profiles, batch_schedule,
   batch_tasks, inventory_{hops,fermentables,yeasts,miscs}, order/recipe attachments
2. 🟡 **MEDIUM**: Wire the existing Playwright e2e specs into CI (they exist but
   are not yet run by `pr-validation.yml`)
3. 🟡 **MEDIUM**: Add integration tests for cross-router user workflows
4. 🟢 **LOW**: Raise the coverage floor as gaps close (issue #13 targets 80%)

---

## 1. Current Test Coverage Assessment

### Backend Tests (~66 pytest files)

Organised under `services/backend/tests/`:
- `test_endpoints/` — ~50 endpoint suites covering batches (+ inventory
  availability and full workflow), recipes (+ metrics), beer styles (+ refresh,
  fact-check, match confidence), calculators, devices, equipment profiles,
  fermentables, fermentation profiles/readings, health, Home Assistant, hops
  (+ decay, schedule, unit normalization), ingredient library/substitutes,
  inventory management, logs, miscs, pagination, product comparison/variants/
  from-url, profile import, questions, references, redis
  cache, settings, stock ledger, style guidelines/styles, users, version, water
  profiles/style targets, yeasts (+ management), and Brewfather/BeerXML import.
- `test_modules/` — brewing & equipment calculations, product matching/scraping,
  recipe service, schema manager, admin account, seed catalog, style matching.
- `test_seeds/` — seed data validation (e.g. American IPA, the inventory
  ledger seed).
- Top-level suites — `test_auth.py`, `test_rate_limit.py`,
  `test_beerxml_parser.py`, `test_lifespan.py`, `test_yeast_viability.py`,
  `test_yeast_harvest_graph.py`, `test_recipe_style_name.py`, plus
  `test_cors.py` and shared `conftest.py`.

### Frontend Tests (16 Vitest specs + 11 Playwright e2e specs)

```
services/nuxt3-shadcn/test/            # Vitest unit/component (16 specs)
├── composables/  useViewMode, useStatusColors, useHelpers
└── components/   Loading, Card, DataTable, BatchCard,
                  BatchGanttTimeline, BoilScheduleCard, MashProfileCard,
                  WaterAdditionsCard, StyleComparisonCard,
                  FermentationProfileCard, EquipmentProfileCard,
                  CheckDatabaseConnection

services/nuxt3-shadcn/e2e/             # Playwright (navigation, library, equipment)
services/nuxt3-shadcn/tests/e2e/specs/ # Playwright (recipes, recipe-management,
                                       # profile-configuration, library,
                                       # inventory-management, equipment,
                                       # beerxml-import, batch-workflow)
```

---

## 2. Test Infrastructure Review

### Backend Testing Stack:
- **Framework**: pytest
- **Database**: in-memory SQLite (`sqlite:///:memory:`) with a shared
  `StaticPool` (see `services/backend/database.py` and `tests/conftest.py`),
  so every test shares one connection and schema. `conftest.py` refuses to run
  against a non-SQLite engine unless `ALLOW_NON_SQLITE_TEST_DB=1`.
- **Fixtures**: `conftest.py` provides the FastAPI test client and DB session.
- **Status**: ✅ green. The historical `attempt to write a readonly database`
  error is resolved.

### Frontend Testing Stack:
- **Unit/component**: Vitest (`vitest.config.ts`) + @vue/test-utils — 16 specs.
- **End-to-end**: Playwright — 11 specs across `e2e/` and `tests/e2e/specs/`.
- **Route smoke sweep**: Playwright (`playwright.smoke.config.ts`,
  `tests/smoke/`) — loads every static route of the *built* app in chromium and
  fails if a page does not render. See "Route smoke sweep" below.

### Current Test Execution Status:
```bash
✅ Backend: green on in-memory SQLite; ~73% line coverage
✅ Frontend unit: Vitest specs run in CI
✅ Frontend route smoke: every static route of the built app, on every PR
⚠️  Frontend e2e: Playwright specs exist but are not yet run by CI
✅ CI/CD: .github/workflows/pr-validation.yml gates every PR
          (backend lint + pytest w/ 70% floor, frontend unit tests + build,
           version-consistency, and clean alembic migration checks)
          .github/workflows/route-smoke.yml runs the route smoke sweep
```

### Route smoke sweep (issue #364)

The layer that answers one question nothing else asks: *does this page render at
all in the app we actually ship?* `/products` was dead for three months because
unit tests never mount a page, `yarn build` compiles a page that throws at
runtime without complaint, and no test had ever loaded the built app.

```bash
cd services/nuxt3-shadcn
yarn build && yarn test:smoke      # 43 tests, ~20 s, no backend needed
PLAYWRIGHT_BASE_URL=http://host:3021 yarn test:smoke   # against a running app
```

- Routes come from the `pages/` tree, so a new page is swept automatically.
  Routes with a dynamic segment are reported as not covered.
- A route fails if the document is not served, if nothing mounts into `#__nuxt`,
  if an uncaught exception reaches the browser, if any response is a 5xx, if the
  app redirects to `/login`, or if Nuxt renders its error page. The last is the
  one that catches a throw during `<script setup>`: Nuxt swallows it into the
  error page, so there is no uncaught exception to observe.
- No backend, no database: "signed in" is a stubbed `/auth/me` answer for a
  context passed to `seedSession` (the real session is an HttpOnly cookie,
  #614), and every outbound request is answered in the browser
  (`tests/smoke/stubApi.ts`). Keep it that way — the moment it needs a server it
  stops being cheap enough to gate every PR.
- It asserts nothing about *content*. Data-level assertions belong in the e2e
  suite under `tests/e2e/`.

---

## 3. Frontend Testing Gap Analysis

### 🔴 **Critical Gaps** (P0 - Must Have):

#### Missing Composable Tests:
```typescript
// services/nuxt3-shadcn/composables/
❌ useApi.ts          - HTTP client wrapper (CRITICAL)
❌ useRecipes.ts      - Recipe data fetching
❌ useBatches.ts      - Batch data fetching  
❌ useInventory.ts    - Inventory management
❌ useCalculators.ts  - Brewing calculations
```

**Impact**: These composables power the entire frontend data layer. Without tests, refactoring is risky.

**Recommended Tests**:
```typescript
// Example: useApi.test.ts
describe('useApi', () => {
  it('should handle successful GET requests', async () => {})
  it('should handle 404 errors gracefully', async () => {})
  it('should handle 500 errors gracefully', async () => {})
  it('should include proper headers', async () => {})
})
```

#### Missing Page Tests:
```vue
// services/nuxt3-shadcn/pages/
❌ index.vue           - Dashboard (uses useBatches, useRecipes)
❌ recipes/index.vue   - Recipe list (uses useRecipes)
❌ batches/index.vue   - Batch list (uses useBatches)
❌ tools.vue           - Calculators (pure logic, easy to test)
❌ inventory/hops.vue  - Hop inventory
❌ inventory/fermentables.vue
❌ inventory/yeasts.vue
❌ inventory/miscs.vue
```

**Recommended Focus**: Start with `tools.vue` (pure functions, no API calls).

### 🟡 **High Priority Gaps** (P1):

#### Missing Component Tests:
```typescript
// Key shadcn-vue components being used:
❌ Button.vue
❌ Card.vue
❌ Input.vue  
❌ Select.vue
❌ Table.vue
❌ Badge.vue
❌ Dialog.vue
❌ Label.vue (we created this)
```

**Note**: Most shadcn components are well-tested upstream, but we should test our custom Label component.

#### Missing Integration Tests:
```typescript
❌ Recipe creation workflow (form → API → redirect)
❌ Batch creation from recipe
❌ Inventory CRUD operations
❌ Search/filter functionality
❌ Calculator accuracy tests
```

---

## 4. Backend Testing Gap Analysis

### 🔴 **Genuinely uncovered routers** (no dedicated endpoint suite):

```
❌ suppliers.py / supplier_products.py   - supplier catalog
❌ mash_profiles.py                       - mash profile CRUD
❌ batch_schedule.py / batch_tasks.py     - batch scheduling & tasks
❌ inventory_hops.py / inventory_fermentables.py
   inventory_yeasts.py / inventory_miscs.py  - per-ingredient inventory routers
❌ order_attachments.py / recipe_attachments.py - file attachment endpoints
```

These are the highest-value additions: each is a live router reachable from the
frontend but without a `test_endpoints/test_*.py` counterpart.

### 🟡 **Other standing gaps**:

```python
❌ Input validation edge cases across newer routers
❌ Database constraint violation paths
❌ Cross-router integration (recipe → batch → inventory allocation)
❌ Playwright e2e specs are not executed in CI (see §9)
```

### 🟡 **Medium Priority Gaps** (P2):

```python
# Missing model tests:
❌ Recipe model validation
❌ Batch status transitions
❌ Inventory stock calculations
❌ Equipment profile calculations
❌ Water chemistry calculations
```

---

## 5. Priority Test Implementation Plan

### **Phase 1: Foundation (Week 1-2)** 🔴

#### Backend:
1. ✅ Fix SQLite permissions issue
   ```bash
   # Option A: Use PostgreSQL test database
   # Option B: Fix Docker volume permissions
   # Option C: Use pytest-docker plugin
   ```

2. ✅ Add model validation tests
   ```python
   tests/test_models/
   ├── test_recipe_model.py
   ├── test_batch_model.py
   └── test_inventory_models.py
   ```

3. ✅ Add critical endpoint tests (if missing):
   ```python
   - POST /recipes (with invalid data)
   - PUT /recipes/:id (with conflicts)
   - DELETE /recipes/:id (with batches)
   ```

#### Frontend:
1. ✅ Test all composables:
   ```typescript
   test/composables/
   ├── useApi.test.ts (CRITICAL)
   ├── useRecipes.test.ts
   ├── useBatches.test.ts
   └── useInventory.test.ts
   ```

2. ✅ Test calculator functions:
   ```typescript
   test/utils/
   └── brewingCalculations.test.ts
   ```

### **Phase 2: Core Features (Week 3-4)** 🟡

#### Frontend:
1. ✅ Add page tests (integration):
   ```typescript
   test/pages/
   ├── tools.test.ts          - Easiest (pure logic)
   ├── recipes-index.test.ts  - List page
   └── batches-index.test.ts  - List page
   ```

2. ✅ Add custom component tests:
   ```typescript
   test/components/
   └── Label.test.ts
   ```

#### Backend:
1. ✅ Add integration tests:
   ```python
   tests/test_integration/
   ├── test_recipe_to_batch_workflow.py
   └── test_inventory_allocation.py
   ```

### **Phase 3: Polish (Week 5-6)** 🟢

1. ✅ Add E2E tests:
   ```typescript
   e2e/
   ├── recipe-creation.spec.ts
   ├── batch-workflow.spec.ts
   └── inventory-management.spec.ts
   ```

2. ✅ Performance tests:
   ```python
   tests/test_performance/
   └── test_large_datasets.py
   ```

3. ✅ Visual regression tests (optional)

---

## 6. Test Data Strategy

### Recommended Approach:

#### **Option A: Factories** (Recommended)
```python
# Use factory_boy for flexible test data
class RecipeFactory(factory.Factory):
    class Meta:
        model = Recipe
    
    name = factory.Faker('word')
    type = 'All Grain'
    abv = factory.Faker('pyfloat', min_value=3.0, max_value=12.0)
    # ...
```

**Pros**: Flexible, less brittle, easy to customize per test  
**Cons**: Requires factory_boy library

#### **Option B: Fixtures**
```python
@pytest.fixture
def sample_recipe(db_session):
    recipe = Recipe(name="Test IPA", type="All Grain", ...)
    db_session.add(recipe)
    db_session.commit()
    return recipe
```

**Pros**: Simple, built-in to pytest  
**Cons**: Can become repetitive, harder to maintain

#### **Recommendation**: Use **seed_data.py** for complex scenarios, factories for simple tests

---

## 7. Quick Wins List

### Easy Tests to Implement First:

1. ✅ **Test brewing calculations** (Already exists!)
   ```python
   tests/test_modules/test_brewing_calculations.py
   ```

2. ✅ **Test tools.vue calculators**:
   ```typescript
   // Pure functions, no API calls, easy to test
   test/pages/tools.test.ts
   ```

3. ✅ **Test useApi error handling**:
   ```typescript
   // Critical composable, straightforward logic
   test/composables/useApi.test.ts
   ```

4. ✅ **Test health endpoint** (Already exists!)
   ```python
   tests/test_endpoints/test_health.py
   ```

5. ✅ **Test custom Label component**:
   ```typescript
   // Simple component we created
   test/components/Label.test.ts
   ```

---

## 8. Testing Best Practices Guide

### Backend (Python/pytest):

```python
# ✅ Good: Use descriptive test names
def test_create_recipe_with_valid_data_returns_201():
    pass

# ❌ Bad: Vague test names
def test_recipe():
    pass

# ✅ Good: Use fixtures for setup
@pytest.fixture
def client():
    return TestClient(app)

# ✅ Good: Test one thing per test
def test_recipe_name_is_required():
    response = client.post("/recipes", json={})
    assert response.status_code == 422
    assert "name" in response.json()["detail"]

# ✅ Good: Use AAA pattern (Arrange, Act, Assert)
def test_delete_recipe():
    # Arrange
    recipe = create_test_recipe()
    
    # Act
    response = client.delete(f"/recipes/{recipe.id}")
    
    # Assert
    assert response.status_code == 204
```

### Frontend (TypeScript/Vitest):

```typescript
// ✅ Good: Mock external dependencies
vi.mock('~/composables/useApi', () => ({
  useApi: vi.fn(() => ({
    get: vi.fn(() => Promise.resolve({ data: mockData }))
  }))
}))

// ✅ Good: Test user interactions, not implementation
it('should filter recipes by search term', async () => {
  const { getByPlaceholderText, getAllByRole } = render(RecipesIndex)
  
  const searchInput = getByPlaceholderText('Search recipes...')
  await userEvent.type(searchInput, 'IPA')
  
  const recipes = getAllByRole('row')
  expect(recipes).toHaveLength(3) // Only IPAs shown
})

// ✅ Good: Test edge cases
it('should show empty state when no recipes exist', async () => {
  vi.mocked(useRecipes).mockReturnValue({
    recipes: ref([]),
    loading: ref(false),
    error: ref(null)
  })
  
  const { getByText } = render(RecipesIndex)
  expect(getByText('No recipes found')).toBeInTheDocument()
})
```

---

## 9. CI/CD Test Integration

**Already in place**: `.github/workflows/pr-validation.yml` runs on every PR with
jobs for Backend Lint (flake8), Backend Tests (pytest, `--cov-fail-under=70`),
Frontend Build Check (unit tests + type generation + build), Version Consistency,
and clean Alembic migrations against Postgres. The main remaining gap is that the
Playwright **e2e** specs are not yet wired into CI.

### Reference workflow (illustrative — adds the missing e2e job):

```yaml
name: Test Suite

on: [push, pull_request]

jobs:
  backend-tests:
    runs-on: ubuntu-latest
    services:
      postgres:
        image: postgres:15
        env:
          POSTGRES_DB: test_db
          POSTGRES_PASSWORD: test
        ports:
          - 5432:5432
    steps:
      - uses: actions/checkout@v3
      - name: Run pytest
        run: |
          cd services/backend
          pytest tests/ -v --cov=. --cov-report=xml

  frontend-tests:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      - name: Run Vitest
        run: |
          cd services/nuxt3-shadcn
          npm ci
          npm run test:unit -- --coverage

  e2e-tests:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      - name: Run E2E tests
        run: |
          docker-compose up -d
          cd services/nuxt3-shadcn
          npm run test:e2e
```

---

## 10. Metrics & Goals

### Current State (2026-07-02):
```
Backend Coverage:  ~73% (CI floor 70%)
Frontend:          16 Vitest specs (unit tests run in CI)
E2E Tests:         11 Playwright specs authored; not yet run in CI
Test Execution:    ✅ Backend + frontend unit green
```

### Target State (3 months):
```
Backend Coverage:  ≥80%
Frontend Coverage: ≥70%
E2E Tests:         5+ critical workflows
Test Execution:    ✅ All passing in CI/CD
```

### Weekly Goals:
- **Week 1**: Fix test execution, add composable tests
- **Week 2**: Add model validation tests
- **Week 3**: Add page integration tests
- **Week 4**: Add E2E tests for core workflows
- **Weeks 5-6**: Reach 70% coverage target

---

## 11. Immediate Action Items

### Next:
1. 🔴 **Add endpoint suites for uncovered routers** (suppliers, mash_profiles,
   batch_schedule/tasks, inventory_* routers, attachments — see §4)
2. 🟡 **Wire Playwright e2e into CI** so the 11 authored specs actually run
3. 🟡 **Add cross-router integration tests** (recipe → batch → inventory)
4. 🟢 **Raise the coverage floor** toward the 80% target (issue #13)

### Commands to Run:
```bash
# Backend tests (in-memory SQLite, no setup needed):
docker exec hoppybrew-backend pytest tests/ -v --cov

# Frontend tests:
cd services/nuxt3-shadcn
npm run test:unit

# Coverage report:
npm run test:unit -- --coverage
```

---

## 12. Resources & Documentation

### Pytest Resources:
- [pytest documentation](https://docs.pytest.org/)
- [pytest-django](https://pytest-django.readthedocs.io/)  
- [factory_boy](https://factoryboy.readthedocs.io/)

### Vitest Resources:
- [Vitest documentation](https://vitest.dev/)
- [@vue/test-utils](https://test-utils.vuejs.org/)
- [Testing Library](https://testing-library.com/)

### E2E Testing:
- [Playwright](https://playwright.dev/)
- [Cypress](https://www.cypress.io/)

---

## Summary

**Status**: Backend + frontend unit suites green in CI ✅

**Standing gaps**:
1. Several live routers lack dedicated endpoint suites (see §4)
2. Playwright e2e specs are authored but not yet run in CI

**Recommended Next Steps**:
1. Add endpoint suites for the uncovered routers
2. Wire Playwright e2e into CI
3. Add cross-router integration tests
4. Raise the coverage floor toward 80% (issue #13)

---

**Last reviewed**: 2026-07-02 (full-codebase audit, issue #255)
