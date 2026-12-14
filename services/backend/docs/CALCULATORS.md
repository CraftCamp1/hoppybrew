# Brewing Calculators API Documentation

This document describes the brewing calculator endpoints available in the HoppyBrew API.

## Units

Every calculator takes and returns **litres, kilograms, grams and degrees
Celsius**. Where a published formula is stated in US units (Tinseth's 7490,
Morey's malt colour units, Palmer's quarts per pound, the CO2 solubility chart
in Fahrenheit) the conversion happens inside the formula, at its own boundary.

Carbonation and priming moved to litres and Celsius in release 7 (#397/#398).
The remaining six -- IBU, colour, strike water, yeast starter, dilution and
water chemistry -- moved in release 16 (T12, #401), which **renamed** each
field rather than redefining it: a request in the old shape is a 422 on the
missing new field, not a confidently wrong answer in the wrong unit.

| Endpoint | Old field (<= release 15) | New field |
|---|---|---|
| `ibu` | `weight_oz`, `batch_size_gal` | `weight_g`, `batch_size_l` |
| `srm` | `grain_weight_lbs`, `batch_size_gal` | `grain_weight_kg`, `batch_size_l` |
| `strike-water` | `grain_weight_lbs`, `mash_temp_f`, `grain_temp_f`; response `volume_quarts`, `temperature_f` | `grain_weight_kg`, `mash_temp_c`, `grain_temp_c`; response `volume_l`, `temperature_c` |
| `yeast-starter` | `volume_gal` | `volume_l` |
| `dilution` | `current_volume_gal`; response `water_to_add_gal`, `final_volume_gal` | `current_volume_l`; response `water_to_add_l`, `final_volume_l` |
| `water-chemistry` | `grain_bill_lbs` | `grain_bill_kg` |
| `hop-schedule` | `batch_size_gal`, `hops[].amount_oz`; response `amount_oz` | `batch_size_l`, `hops[].amount_g`; response `amount_g` |

`strike-water`'s `water_to_grain_ratio` keeps its name and changed meaning:
litres per kilogram (default 3.0) where it was quarts per pound (default 1.25).
It is safe to reuse the name because the three fields beside it all changed,
so an old-shape request cannot reach the formula.

Three colour scales are in play, and since #427 they are converted in one
place, `modules/colour.py` (mirrored for the browser in
`services/nuxt3-shadcn/lib/colour.ts`, both held to
`tests/fixtures/colour_reference.json`): `EBC = 1.97 * SRM` and
`SRM = 1.3546 * degL - 0.76`. Morey's equation takes degrees Lovibond and
produces SRM, so `POST /calculators/srm` takes the malt colour together with
the scale it is on (`color_unit`) and returns both SRM and EBC. Malt colour on
recipe and batch fermentables is stored in **SRM** (what Brewfather exports);
see the docstring of `modules/colour.py`.

Since #428 the Tools page and the recipe and brew-day screens call these
endpoints instead of computing in the browser.
`tests/fixtures/calculator_contract.json` lists the requests the pages send and
the answers the endpoints give; the backend replays it against the real
endpoints and the frontend's page tests are served from it.

## Available Calculators

### 1. ABV Calculator
**Endpoint:** `POST /calculators/abv`

Calculate Alcohol by Volume from original and final gravity readings.

**Request Body:**
```json
{
  "original_gravity": 1.050,
  "final_gravity": 1.010
}
```

**Response:**
```json
{
  "abv": 5.25
}
```

**Formula:** ABV = (OG - FG) * 131.25

---

### 2. IBU Calculator (Tinseth)
**Endpoint:** `POST /calculators/ibu`

Calculate International Bitterness Units using the Tinseth model.

**Request Body:**
```json
{
  "alpha_acid": 12.0,
  "weight_g": 57.0,
  "boil_time_min": 60.0,
  "batch_size_l": 20.0,
  "gravity": 1.050
}
```

**Response:**
```json
{
  "ibu": 78.9
}
```

**Formula:** `IBU = U * (alpha_fraction * grams * 1000) / litres`, where `U` is
Tinseth's utilization. An IBU is a milligram of isomerised alpha acid per litre,
so the 1000 is just milligrams per gram -- the familiar 7490 is the same
constant carried into ounces and gallons.

This is one boil addition with no hop form: Tinseth as published. A recipe's
IBU (the recipe metrics and the scale preview) goes through
`brewing_calculations.recipe_ibu`, the same function with each hop's use and
form, the way Brewfather computes it (#454):

| Hop use | Utilisation |
|---|---|
| Boil | Tinseth at the OG for its minutes, plus what it gains during a hop stand (below) |
| First Wort | As a boil addition for its minutes (the boil time if it has none); no bonus |
| Aroma / Whirlpool / Hopstand / Flameout | `U_rel(T) x Tinseth(stand minutes)`, `U_rel(T) = 2.39e11 x e^(-9773 / T)` (T in K), at 80 C (0.229) |
| Dry Hop, Mash | None |

- Every addition is divided by the **batch volume**, not the pre-boil volume.
- **Pellets (and Cryo) x 1.10**; whole, plug, extract and an unknown form x 1.0.
- While a recipe has a hop stand, each boil addition keeps isomerising through
  it: `U(t) + U_rel x (U(t + stand) - U(t))`, the stand being the longest
  hop-stand addition.
- The hop-stand temperature is not stored, so every stand is taken at 80 C.

Sources and the reasoning for each rule are beside the code in
`modules/brewing_calculations.py`.

---

### 3. SRM Color Calculator (Morey)
**Endpoint:** `POST /calculators/srm`

Estimate beer color using the Morey equation.

**Request Body:**
```json
{
  "grain_color": 3.0,
  "color_unit": "lovibond",
  "grain_weight_kg": 4.5,
  "batch_size_l": 20.0
}
```

**Response:**
```json
{
  "srm": 4.88,
  "ebc": 9.62
}
```

**Notes:**
- `color_unit` is `ebc`, `srm` or `lovibond` (default `lovibond`, Morey's own
  input); the colour is converted to Lovibond before Morey sees it. 6 EBC with
  `"color_unit": "ebc"` gives 4.67 SRM / 9.20 EBC
- Malt colour units are pounds per US gallon by definition, so kilograms and
  litres convert inside the formula (one factor of 8.3454)

---

### 4. Strike Water Calculator
**Endpoint:** `POST /calculators/strike-water`

Calculate strike water temperature and volume for mashing.

**Request Body:**
```json
{
  "grain_weight_kg": 5.0,
  "mash_temp_c": 67.0,
  "grain_temp_c": 20.0,
  "water_to_grain_ratio": 3.0
}
```

**Response:**
```json
{
  "volume_l": 15.0,
  "temperature_c": 73.42
}
```

**Notes:**
- `water_to_grain_ratio` defaults to 3.0 litres per kilogram if not specified
- `strike = target + (0.41 / ratio) * (target - grain)`, the infusion equation
  from Palmer's `Tw = (0.2 / R)(T2 - T1) + T2` with R converted to L/kg
- `mash_temp_c` is held to 20-90 C and `grain_temp_c` to -10-45 C, so an
  unconverted Fahrenheit temperature is a 422 rather than a mash at 152 C
- Until release 16 this endpoint applied the metric 0.41 to a ratio in quarts
  per pound and overshot the strike temperature by a factor of 2.09

---

### 5. Priming Sugar Calculator
**Endpoint:** `POST /calculators/priming-sugar`

Calculate priming sugar needed for bottle carbonation.

**Request Body:**
```json
{
  "volume_l": 19.0,
  "carbonation_level": 2.4,
  "temp_c": 20.0,
  "sugar_type": "table"
}
```

**Response:**
```json
{
  "grams": 111.41,
  "oz": 3.93,
  "residual_co2_volumes": 0.86,
  "co2_volumes_to_add": 1.54
}
```

**Notes:**
- `temp_c` is the highest beer temperature since fermentation finished; it sets
  how much CO2 the beer already holds, which is subtracted from the target
- `grams` is 0 when the beer already holds the target, and
  `residual_co2_volumes` is what lets a caller explain why

**Sugar Types:**
- `table`: Table sugar (sucrose)
- `corn`: Corn sugar (dextrose)
- `dme`: Dry malt extract
- `honey`: Honey

---

### 6. Yeast Starter Calculator
**Endpoint:** `POST /calculators/yeast-starter`

Calculate yeast starter requirements based on beer characteristics and yeast age.

**Request Body:**
```json
{
  "og": 1.060,
  "volume_l": 20.0,
  "yeast_age_months": 0.0,
  "target_cell_count": null,
  "pitch_rate": 0.75,
  "cells_per_package_billions": 100
}
```

**Response:**
```json
{
  "cells_needed_billions": 221.07,
  "packages": 3,
  "starter_size_ml": 1211,
  "gravity_plato": 14.74
}
```

**Notes:**
- `target_cell_count` is optional; if not provided, calculated based on gravity and volume
- `pitch_rate` is million cells/mL/°P: 0.75 (default) for ales, 1.5 for lagers
  and high-gravity worts; ignored when `target_cell_count` is given
- `gravity_plato` is the Plato the count was worked out from: the standard
  Plato/SG relation (`unit_conversions.sg_to_plato`), so 1.060 is 14.74 °P
  (before #542 it was gravity points / 4, 15.0 °P)
- `cells_per_package_billions` is the viable cells in one fresh package,
  10 to 500 (422 outside): 100 (the default, and what every answer before it
  assumed) for a liquid vial or pouch, 200 for an XL pouch. The recipe page's
  pitch dialog sends it; the Tools tab leaves it out
- The package loses 20% of that a month (`yeast_age_months`), down to a floor
  of 20%; the age applies to whatever size the package is
- Two ways to the count: `packages` is how many to pitch straight;
  `starter_size_ml` is the starter that grows **one** package up to the count,
  at 1 L per 100 billion new cells, at least 1 L, and 0 when one package is
  enough. Worked example above: 221.07 - 100 = 121.07 billion to grow, 1211 mL
- An `og` of 1.000 or less is refused (422)

---

### 7. Dilution Calculator
**Endpoint:** `POST /calculators/dilution`

Calculate water needed to dilute wort to target gravity.

**Request Body:**
```json
{
  "current_og": 1.060,
  "current_volume_l": 20.0,
  "target_og": 1.050
}
```

**Response:**
```json
{
  "water_to_add_l": 4.0,
  "final_volume_l": 24.0
}
```

**Notes:**
- Returns 0 water to add if target gravity is higher than or equal to current gravity
- Both gravities must be above 1.000 (water); anything else is a 422

---

### 8. Carbonation Pressure Calculator
**Endpoint:** `POST /calculators/carbonation`

Calculate carbonation pressure for a given temperature and CO2 volumes.

**Request Body:**
```json
{
  "temp_c": 3.33,
  "co2_volumes": 2.5
}
```

**Response:**
```json
{
  "psi": 11.25,
  "bar": 0.78
}
```

**Notes:**
- Higher temperatures require higher pressures to achieve the same CO2 volumes
- This is the *total* holding pressure, so unlike priming it does not subtract
  the CO2 already in solution -- that CO2 is part of what the pressure holds
- A negative result means the beer already holds more than the target at that
  temperature and should be vented rather than pressurised

---

### 9. Water Chemistry Calculator
**Endpoint:** `POST /calculators/water-chemistry`

Estimate the mash pH from the mash water **and the grain bill** (#429). The
model -- Troester (2009) in EZ Water's form -- and its limits are written up
in `modules/mash_ph.py`.

**Request Body:**
```json
{
  "water_profile": {
    "calcium": 50,
    "magnesium": 10,
    "sodium": 15,
    "chloride": 60,
    "sulfate": 120,
    "bicarbonate": 80
  },
  "grist": [
    {"name": "Pilsner", "weight_kg": 4.5, "color": 3.5},
    {"name": "Caramel 150", "weight_kg": 0.5, "color": 150}
  ],
  "color_unit": "ebc",
  "mash_water_l": 15.0,
  "target_ph": 5.4
}
```

**Response** (abridged; `malts` lists how each line was classified):
```json
{
  "residual_alkalinity": 24.1,
  "residual_alkalinity_meq_l": 0.48,
  "grist_ph": 5.67,
  "mash_thickness_l_per_kg": 3.0,
  "estimated_ph": 5.69,
  "ph_target": 5.4,
  "ph_difference": 0.29,
  "uncertainty_ph": 0.15,
  "malts": [],
  "notes": []
}
```

**Notes:**
- Residual alkalinity is Kolbach's, `HCO3/61 - Ca/(20.04 * 3.5) - Mg/(12.15 * 7)`
  in mEq/L (and x 50 for ppm as CaCO3)
- Each malt gets a distilled-water pH from its class (base by colour, wheat,
  crystal by colour, roasted), worked out from its name and colour unless
  `kind` is given; sugars and extracts are left out; acidulated malt lowers the
  pH 0.1 per 1 % of the grist
- The RA shift is `(0.013 * L/kg + 0.013) * RA`; without `mash_water_l` a
  thickness of 3 L/kg is assumed and `notes` says so
- Good to about +/- 0.15 pH for pale and amber grists; a pH meter is the
  measurement
- `grain_bill_kg` (one number, validated and ignored) was replaced by `grist`;
  a request in the old shape is a 422

---

### 10. Hop Schedule Optimizer
**Endpoint:** `POST /calculators/hop-schedule`

Calculate IBU contributions and utilization for each hop addition in a recipe. Provides detailed analysis for hop schedule design.

**Request Body:**
```json
{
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
}
```

**Response:**
```json
{
  "total_ibu": 52.3,
  "hop_contributions": [
    {
      "name": "Magnum",
      "time_min": 60.0,
      "amount_g": 28.0,
      "ibu": 42.6,
      "utilization": 25.4,
      "type": "Bittering",
      "form": "Pellet"
    },
    {
      "name": "Cascade",
      "time_min": 15.0,
      "amount_g": 28.0,
      "ibu": 9.7,
      "utilization": 12.6,
      "type": "Aroma",
      "form": "Pellet"
    }
  ]
}
```

**Notes:**
- Uses the same utilization function as the recipe IBU, so the utilization
  shown next to a row's IBU is the one that produced it
- Each addition is a boil addition; a `"form": "Pellet"` (or Cryo) gets the
  10 % more utilization Brewfather gives pellets (#454); as whole hops the
  example's two rows would be 38.8 and 8.8 IBU
- Provides individual hop utilization percentages
- Supports any number of hop additions
- Each hop can have custom alpha acid, amount, and boil time
- Returns sorted contributions for visualization

---

### 11. Hop Substitution Suggestions
**Endpoint:** `POST /calculators/hop-substitutions`

Get suggestions for alternative hop varieties with similarity scores based on flavor profiles and characteristics.

**Request Body:**
```json
{
  "hop_name": "Cascade",
  "alpha_acid": 5.5
}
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

**Notes:**
- Similarity scoring based on flavor profiles and brewing characteristics
- Case-insensitive hop name matching; surrounding spaces are ignored, and
  `original_hop` is the table's spelling (or the trimmed name if unknown)
- Includes hop origin and typical alpha acid ranges
- Order: with `alpha_acid` (0-100), the substitute whose typical alpha range is
  closest to it first (0 inside the range), ties by similarity; without it,
  highest similarity first. The response above is the order without `alpha_acid`;
  with 5.5 % it is Amarillo, Centennial, Citra, Columbus
- Returns empty array if hop variety not found in database
- Every substitute named in the table has a row of its own, so none is dropped

**Supported Hop Varieties (27 total):**
- **American**: Cascade, Centennial, Citra, Mosaic, Simcoe, Amarillo, Columbus, Chinook,
  Sterling, Liberty, Crystal, Nugget, Warrior, El Dorado, Azacca, Willamette
- **German/American**: Magnum (grown in both regions)
- **German**: Hallertau, Tettnanger
- **Czech**: Saaz
- **Slovenian**: Styrian Golding
- **British**: Fuggle, East Kent Golding, Progress
- **Australian**: Galaxy
- **New Zealand**: Nelson Sauvin, Motueka

The 11 varieties added in #542 take their alpha range and aroma from published
variety sheets: USA Hops' *Variety Manual* (2018) for the American ones,
Hopsteiner's variety sheets for Motueka and Styrian Golding, and the British
Hop Association for Progress. The similarity scores are judgements, as before.

---

## Testing

All calculators have comprehensive unit and integration tests. To run the tests:

```bash
cd services/backend
python -m pytest tests/test_modules/test_brewing_calculations.py -v
python -m pytest tests/test_endpoints/test_calculators.py -v
python -m pytest tests/test_endpoints/test_hop_schedule.py -v
```

## API Documentation

Interactive API documentation is available at:
- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

## Error Handling

All endpoints validate input parameters and return appropriate HTTP status codes:
- `200`: Successful calculation
- `422`: Validation error (invalid input parameters)
- `500`: Server error (calculation error)

## Formulas and References

- **ABV**: `(OG - FG) * 131.25`, the standard brewing approximation
- **IBU**: Tinseth's utilization model, as reproduced in John Palmer,
  *How to Brew*, chapter 5; per hop use as Brewfather applies it (see the IBU
  section), with J. P. Hosom's fit to Malowicki's isomerisation kinetics for
  hop stands ("An Analysis of Sub-Boiling Hop Utilization")
- **SRM/EBC**: Dan Morey, "Approximating SRM Beer Color" (1992);
  `SRM = 1.4922 * MCU^0.6859`, `EBC = 1.97 * SRM`
- **Strike Water**: the infusion equation in Palmer, *How to Brew*, "Strike
  Water Temperature": `Tw = (0.2 / R)(T2 - T1) + T2` with R in quarts per
  pound, which is `0.41 / R` with R in litres per kilogram
- **Priming Sugar**: sugar stoichiometry against the residual CO2 the beer
  already holds; sugar yields and the DME/honey figures are cited in
  `modules/brewing_calculations.py`
- **Carbonation**: least-squares regression of the ASBC CO2-solubility chart
  (*Methods of Analysis*, 5th ed., 1949), `P = a(T) + b(T)V - cV^2`
- **Yeast Pitching**: 0.75M cells/mL/degP for ales, the standard ale rate in
  White and Zainasheff, *Yeast* (Brewers Publications, 2010)
- **Water Chemistry**: Kolbach residual alkalinity; Kai Troester, "The effect
  of brewing water and grist composition on the pH of the mash"
  (braukaiser.com, 2009), in the EZ Water Calculator's simplified form
