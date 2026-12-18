# ShelfSignal AI | RT-01

Rank up to 20 shelves per store each morning using yesterday’s sales and system stock. A manager checks the physical shelf before taking action. This is a local historical replay of TalentAP Mega Hackathon 2026 synthetic Saffron Retail data.

## Run from the project root

Tested on Windows with CPython 3.12.14, PowerShell, a 64-bit CPU and the versions in FULL_CODE/requirements.txt. The submitted CSV is ready to inspect. To rebuild the app, place the original R1_Phantom_StockOut_Detector.zip **one directory above** this README. Keep the extracted organizer folder intact, beside the project. There is no external model download. Package installation needs connectivity or cached wheels. Inference and the dashboard work offline.

```text
parent/
  R1_Phantom_StockOut_Detector/
    data/   baseline/   evaluate.py
  artifacts/                           generated locally
  Zenith/                              project root, any name
    README.md   .gitignore
    submission/R1_predictions.csv
    FULL_CODE/                         source and tests
```

```powershell
# Skip extraction if the pack is already present.
Expand-Archive -LiteralPath ../R1_Phantom_StockOut_Detector.zip -DestinationPath ..
uv venv ../.venv --python 3.12 --seed
uv pip install --python ../.venv/Scripts/python.exe -r FULL_CODE/requirements.txt
```

With a standard Python 3.12 installation instead of uv, use these two setup commands.

```powershell
py -3.12 -m venv ../.venv
../.venv/Scripts/python.exe -m pip install -r FULL_CODE/requirements.txt
```

**One-command reproduction** includes organizer baseline, evaluation, model selection, refit, all supported test mornings, submission validation and dashboard caches.

```powershell
../.venv/Scripts/python.exe FULL_CODE/run_pipeline.py
```

Run all tests after training. The Streamlit command alone starts the demo with existing artifacts.

```powershell
../.venv/Scripts/python.exe -m pytest FULL_CODE/tests -q
../.venv/Scripts/python.exe -m streamlit run FULL_CODE/app.py --server.headless=true --server.address=127.0.0.1 --browser.gatherUsageStats=false --theme.primaryColor="#087f78" --theme.base=light
```

Open http://127.0.0.1:8501. From a second PowerShell in the project root, optionally verify the real download and capture morning.png and investigation.png in ../artifacts using installed Google Chrome.

```powershell
../.venv/Scripts/python.exe FULL_CODE/demo_check.py
```

Independent scorer and replay commands follow. The dev predictions for the challenger cover exactly the held-out dates and stores. Use the matching filtered truth.

```powershell
../.venv/Scripts/python.exe FULL_CODE/build.py
../.venv/Scripts/python.exe ../R1_Phantom_StockOut_Detector/evaluate.py --submission ../artifacts/baseline/R1_predictions_dev.csv --truth ../R1_Phantom_StockOut_Detector/data/dev_truth.csv --out ../artifacts/baseline.json
../.venv/Scripts/python.exe ../R1_Phantom_StockOut_Detector/evaluate.py --submission ../artifacts/validation.csv --truth ../artifacts/truth.csv --out ../artifacts/validation.json
../.venv/Scripts/python.exe FULL_CODE/verify.py
../.venv/Scripts/python.exe FULL_CODE/run_pipeline.py --data ../R1_Phantom_StockOut_Detector/data --evaluator ../R1_Phantom_StockOut_Detector/evaluate.py --cutoff 2026-09-07 --out-dir ../prefix/submission --artifacts-dir ../prefix/artifacts
```

For a separate input location keep baseline/baseline.py beside data in its parent. The last command limits the challenger input while the organizer script reads its source file independently. A physically shortened Parquet also works. Use separate output paths for partial runs. For custom dashboard paths set SHELF_ARTIFACTS, SHELF_CSV and optionally SHELF_DB in the process environment. Tests use default paths and a complete pack. If loading fails, check the interpreter, install the pinned wheels and rebuild. Use trusted local joblib files only. Do not use Python -O, which disables validation assertions.

## Data and method

* ingest.py checks the sorted full panel, exact date sequence, fixed unique pairs, master keys, numeric values and public label joins. The 7,970,112 observations span 548 days from 1 April 2025 through 30 September 2026, with 14,544 pairs, 25 stores and 800 products. There are 4,987 missing stock values, six complete stock-feed outages and 19 store-days with zero aggregate sales. Gaps in panel rows stop the run. Neither sample file supplies features.
* clock_features.py processes one day at a time. A snapshot for D closes on D−1. Pair-local carry-forward preserves unknown initial stock and records age. Very low volume versus 28 prior days with little breadth or no sales suggests a closure. A stock delta plus sales measures net movement with unknown cause. Rolling demand, inventory and adjustment features cover 7 to 84 days. Same-SKU peers exclude the target and shrink with three extra denominator units. Context includes format, region, product economics and pack size.
* Before a zero run, freeze the prior 84 calendar days of eligible positive-stock, open, valid observations. Smooth mean units and sale frequency with five equivalent SKU/format prior days. Estimate weekday effects from past store volume, bounded at 0.8–1.25. Historical promo and regional holiday lifts of 15% and 7% are heuristics. The main on_promo already reflects organizer scopes. Each eligible silent day adds expected units and −log(1−q), with adjusted q capped at 0.995. The implied zero-run likelihood is exp(−surprise). Correlated days, censored sales, historical shelf problems and imputed stock limit inference. Never-selling pairs have little evidence. The chart uses daily historical forecasts, not future sales.
* model.py and evaluation.py join targets on D only for the 13 labelled stores, 4 June–2 September 2026. Of 687,960 snapshots, 17,618 phantom and 5,538 misplaced are positive. 1,483 delisted and absent truth are negative. Mean positives per store-day were 19.574. IDs, raw dates, episodes and future outcomes never enter predictors. Episodes are used only for diagnostics. Current positive carried stock admitted 99.90% of holdout positives. Probability order with SKU tie-break determines the official 20. The local cache retains 60 candidates per store-day.
* Seed 26. Seven stores trained through July 15. July 16–31 on STR-C6U5, STR-D7PR and STR-H7AO selected compact_7 by precision@20 (0.573958). It uses 110 LightGBM trees with seven leaves, 17 features covering silence, stock, demand, peer decline, feed age and month timing. The compact variant was added during development after first comparator results were visible. Treat the comparison as development evidence. The three August stores were excluded from all fitting, calibration and July selection. The chosen model was refit on ten stores through July 15 and sigmoid-calibrated on their July 16–31 scores. Selection and calibration share July data. Other fitted comparators retain the seven-store fit. The final risk and conditional cause trees use all 13 stores through September 2 with the July sigmoid retained. Cause predictions below 58% conditional confidence stay blank. Calibration can drift after refitting.
* run_pipeline.py writes models.joblib, queue.parquet, history.npz, master extracts, metrics.json with feature names, train stores, seed and source hash, quality.csv, confusion.csv, groups.csv, reliability.csv, scenario.json and evaluator CSV/JSON pairs outside Git. protocol.py uses the unmodified organizer loader and checks exact coverage. The complete Windows build took 28.25 seconds with peak main-process working set 1,273 MB on the measured rerun, excluding child-process memory. Two builds produced SHA-256 B6D29989C8B3EC0F1EC1B1CAF330B65C80BC892166B21315B4A938FD78EA3F23 on this environment. Line endings and numerical libraries can differ across platforms.

## Official evaluation

Full public dev baseline, 13 stores × 91 days, precision@20 0.396492, row recall 0.405122, episode recall 0.199093, ceiling 0.865596. The comparable table below uses only STR-06EU, STR-BFPW and STR-H5GD, August 1–September 2, 2026, 99 store-days. Each morning has a denominator of 20.

| Method | Precision@20 |
|---|---:|
| Organizer seven-day rule | 0.428788 |
| Adaptive surprise | 0.504040 |
| HistGradientBoosting | 0.520707 |
| LightGBM without peer features, 15 leaves | 0.507576 |
| With peers, 15 leaves | 0.511111 |
| With peers, 31 leaves | 0.509596 |
| Selected compact LightGBM | **0.522222** |
| Ceiling | 0.870202 |

The chosen model caught 1,034 of 1,984 positive rows (0.521169) versus 849 (0.427923). Episode recall was 0.316327 versus 0.244898. Of 294 episodes, 201 were missed. First in-window hit averaged 17.23 days after episode start among caught episodes, including episodes already active before August. Zero selected flags hit delisted decoys. Type coverage was 91.01% of flags. Official type accuracy was 89.42% among 945 typed rows with known labels, only 21% for misplaced. The all-snapshot Brier score was 0.02098. Scores in the 80–90% bin averaged 86.5% against 73.6% observed. Treat confidence cautiously.

False-positive rates among negative rows were 3.09% for slow items below 0.5 units/day versus 1.16% otherwise. Express 3.34%, Hyper 1.36%, Market 1.29%. Each format has just one validation store. No closure-like day occurred in this validation slice.

**Hidden performance is unknown.** The submission covers September 3–30, 2026, all 25 stores, 700 lists and 14,000 rows. Organizers score 12 hidden stores. Earlier checks do not alter competition truth. Tests replay the fixed September model after cutting data at September 7 and 23 (3,000 and 11,000 rows) and perturbing sales, inventory and promos after September 9 (4,000 rows). Rank, ID, date, reason and type must match exactly, confidence within 1e−12 absolute. Last supported date is min(September 30, cutoff + 1 day). Before September 2 the pipeline writes an empty test header and skips fitting.

## Demo and responsibility

1. Open Kochi on September 3. Select the first row using its checkbox. SKU-UOPT63 shows 72 system units after 69 zero days, pre-gap demand 4.82/day. Compare SKU-0GPXAP at 0.31/day. Use the 90-day chart and inspect peer sales. Filter the queue and download the complete official CSV.
2. Enter a check with a local alias and notes clearly marked SIMULATED for demonstration. Counts can be unknown. Review and edit in Verification History. SQLite keeps one updatable record per store, morning and SKU, with UTC timestamps. At most 20 distinct checks can be logged per morning. The operational queue prioritizes estimated margin among 60 candidates and suppresses resolved alerts until a new sale or net increase indicates fresh evidence. It never modifies official ranks, the submission, inventory or training data. Keep local logs private. No staff monitoring or attribution of blame.
3. Compare stores in Chain Overview and open Model & Data Health for scorer output, calibration and replay results. For Recovery Simulator choose September 30 and all stores. Change cost, realization or avoided days to see sensitivity.
4. For each store and SKU, count the first alert once until an intervening sale indicates a new incident. Cap avoided days at the next incident to prevent overlap. Expected units = calibrated risk × pre-gap units/day × future selling days avoided × realization. Multiply by master price for revenue or unit margin for gross profit. Subtract every attempted check’s cost from gross profit. Multiply each window amount by 365 / calendar days for an annual scenario.
5. September 3–30 across all stores yields 2,815 candidate incidents and 14,000 attempts. At five days avoided, 80% realization and ₹15 per check, estimated revenue is ₹4,44,646 and gross profit ₹69,082 before ₹2,10,000 labor. Annualized revenue ₹57,96,275, gross profit ₹9,00,531 and **net −₹18,36,969**. Repeating the full competition budget is uneconomic under these assumptions. Break-even cost is about ₹4.93 per attempt. Test selective checks and cooldowns before deployment. Seasonality, substitution, corrections, repeats and demand uncertainty limit extrapolation. These are hypothetical future sales, never observed savings. Physical verification and authorized changes remain essential.

## Attribution and handoff

Organizer sources are the supplied TalentAP Mega Hackathon 2026 RT-01 pack, its README, dictionaries, baseline/baseline.py and unchanged evaluate.py. Background reading supplied with the brief includes [Chuang on POS shelf signals](https://doi.org/10.1016/j.ejor.2017.10.059) and [MIT on phantom inventories](https://dspace.mit.edu/entities/publication/3869cd6f-ce70-4537-a682-33ee76b3c64d). This implementation uses its own heuristics and model.

For submission, replace teamID in the filename with your registered ID. Clone the committed project into a clean directory and archive the tracked tree. Exclude organizer data, environment, model caches, screenshots and verification logs.

