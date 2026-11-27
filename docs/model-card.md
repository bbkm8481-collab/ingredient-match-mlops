# Model card: IngredientMatch nutrition similarity

## Intended use

Portfolio demonstration of reproducible ML engineering. Given an ingredient name, return USDA
foods with similar macronutrient proportions and a per-100 g comparison.
**Not** for medical or dietary advice, allergy decisions, or guaranteed cooking substitutions.

## Inputs and outputs

- Input: `ingredient` (1-200 characters), `top_k` (1-10).
- Output: the resolved USDA food, a name-match score, ranked alternatives with cosine similarity,
  per-feature contributions, and source/candidate/delta for protein, fat, carbohydrate, energy,
  fiber, and sodium.
- Unknown or low-confidence names return 404. The UI always shows the resolved food name so the user
  can see if a vague query matched the wrong food.

## Algorithm

1. **Name resolution:** character 3-5-gram TF-IDF with cosine similarity over USDA descriptions.
   Scores below 0.2 are rejected (a heuristic threshold, not a calibrated probability).
2. **Features:** protein, fat, and carbohydrate per 100 g, each `log1p` transformed, scaled by standard
   deviation (no centering), and L2-normalized per food.
3. **Ranking:** cosine similarity to the resolved food, excluding itself and all-zero profiles.
   Contributions (element-wise products) sum to the score.
4. Energy, fiber, and sodium are displayed but not ranked: energy mostly duplicates macros, and
   fiber/sodium are often missing. Normalization compares **proportions**, so always read the raw
   amounts too (for example, two foods can be similar in proportion but differ in calories).

## Data

323 of 365 foods from USDA Foundation Foods 2025-12-18 (see [data.md](data.md)). Coverage is small
and reflects USDA sampling, not every cuisine or brand.

## Evaluation

| Metric | Meaning | Status |
|---|---|---|
| `training_food_count` | Foods used for training | Logged in MLflow (323) |
| `nonzero_profile_count` | Foods usable for ranking | Logged in MLflow |
| `self_description_retrieval` | Each food's own name resolves to itself | Pipeline sanity check only |
| Recommendation relevance | Human-judged usefulness | **Not measured yet** |

Next step before claiming quality: label 30+ real queries with relevant alternatives and report
recall@5 and agreement between two reviewers.

## Versioning

`model_version` = first 16 hex characters of SHA-256(dataset hash + model config + scikit-learn
version). `metadata.json` also stores the artifact checksum, git commit, MLflow run ID, metrics, and
the dataset manifest. Bump `algorithm_version` (and the guard in `recommender.py`) whenever the
algorithm code changes.

## Drift

Population stability index (reference quantile bins) and missing-rate change per nutrient between
two datasets. PSI > 0.2 or a missing-rate change > 0.1 triggers human review, never automatic retraining.

## Risks

- Similar macros can be very different foods (for example, a meat and a legume); this is expected.
- joblib/pickle files can execute code when loaded; only load artifacts built by this pipeline.
