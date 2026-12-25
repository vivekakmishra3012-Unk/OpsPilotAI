# Synthetic Demonstration Datasets (Clearly Labeled)

All files in `datasets/synthetic/` are **fictional demonstration data** created solely for local testing and demonstrations of **Apex Industrial Manufacturing (Demo Org)**. They do **not** represent real customer equipment failures.

- `M-102_Induction_Motor_Manual.txt` — Synthetic technical manual containing operating thresholds, ISO 20816-inspired vibration limits, bearing SKF 6310-2RS lubrication schedule, and LOTO inspection procedures.
- `M-102_vibration_sample.csv` — Synthetic 48-hour sensor time-series with an injected radial vibration + bearing temperature spike for deterministic anomaly detection testing.

For real-world algorithm benchmarking (never conflated with Apex plant records), download public datasets separately into `datasets/public/`:
- **NASA IMS Bearing Dataset** (run-to-failure vibration benchmark)
- **NASA C-MAPSS Turbofan Dataset** (experimental RUL regression benchmark only — not factory motors)
