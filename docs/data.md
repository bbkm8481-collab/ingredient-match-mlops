# Data contract

## Source

- [USDA FoodData Central downloads](https://fdc.nal.usda.gov/download-datasets/), data type
  **Foundation Foods**, release **2025-12-18** (JSON), 365 foods. Public domain; no API key needed.
- `configs/data.json` pins the URL, the archive SHA-256 (measured from the official download), and
  the JSON member name. A newer release is adopted only through a reviewed change to that file.
- Foundation Foods mostly contains minimally processed foods, plus a few prepared items. It is not a
  culinary substitution, allergy, or medical dataset.

## Output: `data/processed/ingredients.json`

One JSON document with `manifest` (provenance and data-quality counts) and `foods` (rows sorted by
FDC ID). It is written atomically and deterministically: the same input always gives the same bytes
(SHA-256 `92c6d42de859434fc377035e88c130bf607efb42615055af52a7d814fdd4f9aa` for the pinned release).

| Field | Unit (per 100 g edible portion) | USDA nutrient ID | Required |
|---|---|---|---|
| `protein_g` | g | 1003 | yes |
| `fat_g` | g | 1004 | yes |
| `carbohydrate_g` | g | 1005 (by difference) | yes |
| `energy_kcal` | kcal | 2047, else 1008, else 2048 (`energy_nutrient_id` records which) | yes |
| `fiber_g` | g | 1079 | no (null if absent) |
| `sodium_mg` | mg | 1093 | no (null if absent) |

## Rules

- Nutrients are matched by ID, never by display name; units must match exactly.
- Duplicate FDC IDs, duplicate nutrients, wrong data types, NaN/infinity, wrong units, and negative
  values fail the run.
- Exception: carbohydrate by difference is calculated as 100 minus water, protein, fat, and ash,
  so measurement error can make it slightly negative. Values from -1 g to 0 g become 0 and are
  listed in `manifest.adjusted_to_zero` with the original value. In the pinned release this applies to
  10 raw meats and fish (lowest -0.705 g).
- Foods missing a required field are excluded and listed in `manifest.excluded` with the reason.
- Missing optional values stay `null` and are shown as unavailable, never as zero.

## Pinned release results (verified)

| Measure | Value |
|---|---|
| Source foods | 365 |
| Kept | 323 |
| Excluded (missing required nutrients) | 42 |
| Carbohydrate values adjusted to 0 | 10 |
| Kept foods without fiber / sodium | 163 / 5 |
| Longest food name | 106 characters |

## Commands

```powershell
.\.venv\Scripts\python.exe -m ingredient_match.data.download
.\.venv\Scripts\python.exe -m ingredient_match.data.preprocess
```

Both are safe to re-run. Generated data is Git-ignored.
