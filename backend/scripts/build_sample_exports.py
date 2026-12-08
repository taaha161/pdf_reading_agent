"""Regenerate the marketing site's sample Excel/CSV downloads from sampleStatement.json.

Uses the real exporters, so the samples match what a user downloads today.
Run after any export-format change:

    python backend/scripts/build_sample_exports.py   (needs xlsxwriter)
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from services.csv_export import transactions_to_csv  # noqa: E402
from services.xlsx_export import transactions_to_xlsx  # noqa: E402

sample = json.loads((ROOT / "marketing/src/sampleStatement.json").read_text())
rows = sample["transactions"]
out = ROOT / "marketing/public/samples"
(out / "sample-bank-statement.csv").write_text(transactions_to_csv(rows), encoding="utf-8")
(out / "sample-bank-statement.xlsx").write_bytes(transactions_to_xlsx(rows))
print(f"wrote {len(rows)} rows to {out}")
