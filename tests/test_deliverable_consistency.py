"""The hand-built ALCO workbook and deck must show the governed results.

Both files are snapshots that no script regenerates. After the EVE (#18) and survival-horizon
(#21) corrections they kept the superseded figures (combined survival 30 days "within the floor",
rapid-run survival 7 days, worst EVE loss 13.7%, FX as the only breach). These checks read the
cached cell values and slide text directly so a future correction cannot leave them stale.
"""

from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
WORKBOOK = ROOT / "excel" / "Aurelia_Bank_ALCO_Risk_Workbench.xlsx"
DECK = ROOT / "presentation" / "Aurelia_Bank_ALM_Executive_Deck_EN.pptx"
RESULTS = ROOT / "artifacts" / "results"
NS = {"x": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
SHEETS = {"Executive Dashboard": 1, "IRRBB EVE": 6, "Liquidity": 8, "Controls": 10}


def _cells(sheet: str) -> dict[str, str]:
    with zipfile.ZipFile(WORKBOOK) as archive:
        root = ElementTree.fromstring(archive.read(f"xl/worksheets/sheet{SHEETS[sheet]}.xml"))
    values = {}
    for cell in root.iter(f"{{{NS['x']}}}c"):
        value = cell.find("x:v", NS)
        if value is not None and value.text is not None:
            values[cell.get("r")] = value.text
    return values


def _summary() -> dict:
    return json.loads((RESULTS / "executive_summary.json").read_text(encoding="utf-8"))


def test_workbook_liquidity_matches_results() -> None:
    liquidity = pd.read_csv(RESULTS / "liquidity.csv").set_index("scenario")
    cells = _cells("Liquidity")
    assert int(float(cells["I11"])) == int(liquidity.loc["combined", "survival_horizon_days"])
    assert int(float(cells["I12"])) == int(
        liquidity.loc["rapid_digital_run", "survival_horizon_days"]
    )
    dashboard = _cells("Executive Dashboard")
    assert int(float(dashboard["B13"])) == int(liquidity.loc["combined", "survival_horizon_days"])
    assert dashboard["E13"] == "BREACH"


def test_workbook_eve_and_limit_controls_match_results() -> None:
    summary = _summary()
    worst = summary["irrbb"]["worst_eve_loss_tier1_pct"]
    assert abs(float(_cells("IRRBB EVE")["C4"]) * 100 - worst) < 1e-3
    assert abs(float(_cells("Executive Dashboard")["C5"]) * 100 - worst) < 1e-3
    limits = pd.read_csv(RESULTS / "risk_limit_controls.csv")
    cells = _cells("Controls")
    for row_number, control in enumerate(limits.itertuples(), start=6):
        assert cells[f"J{row_number}"] == control.status, control.control_id
        assert abs(float(cells[f"K{row_number}"]) - control.observed) < 1e-5, control.control_id
    assert int(float(cells["C25"])) == summary["controls"]["risk_limit_breaches"]


def test_deck_quotes_current_figures() -> None:
    summary = _summary()
    with zipfile.ZipFile(DECK) as archive:
        text = " ".join(
            re.sub(r"<[^>]+>", " ", archive.read(name).decode("utf-8"))
            for name in archive.namelist()
            if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)
        )
    text = re.sub(r"\s+", " ", text)
    rapid = summary["liquidity"]["rapid_digital_run_survival_horizon_days"]
    combined = summary["liquidity"]["combined_survival_horizon_days"]
    assert f"{rapid} days" in text
    assert f"{combined} vs 30-day floor" in text
    assert f"{summary['irrbb']['worst_eve_loss_tier1_pct']:.1f}%" in text
    for stale in (r"seven-day", r"(?<!\d)7 days", r"13\.7%", r"only formal limit breach"):
        assert not re.search(stale, text), stale
