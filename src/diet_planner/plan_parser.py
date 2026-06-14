"""Parse the 4-week diet-plan DOCX into a structured plan.json.

Stdlib-only (zipfile + ElementTree) so neither the app nor CI needs
python-docx installed. Run:

    python -m diet_planner.plan_parser data/Gym_Adjusted_4Week_VegFatLoss_Plan.docx config/plan.json
"""
from __future__ import annotations

import json
import re
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

WEEKDAYS = ["MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY"]
# Splits a "Pre-Gym 6:30-8AM" style cell into an alphabetic slot label and the
# time portion (everything from the first digit onward).
SLOT_TIME_RE = re.compile(r"^\s*([A-Za-z][A-Za-z /\-]*?)?\s*(\d.*)?$", re.DOTALL)


def _para_text(p: ET.Element) -> str:
    return "".join(t.text for t in p.iter(W + "t") if t.text)


def _cell_text(tc: ET.Element) -> str:
    parts = [_para_text(p) for p in tc.iter(W + "p")]
    return " ".join(s for s in (p.strip() for p in parts) if s)


def _num(s: str):
    m = re.search(r"\d+", s.replace(",", ""))
    return int(m.group()) if m else None


def parse_docx(path: Path) -> dict:
    xml = zipfile.ZipFile(path).read("word/document.xml").decode("utf-8")
    body = ET.fromstring(xml).find(W + "body")

    weeks: list[dict] = []
    cur_week: dict | None = None
    cur_day: dict | None = None

    for el in body:
        tag = el.tag.replace(W, "")
        if tag == "p":
            line = _para_text(el).strip()
            if not line:
                continue
            up = line.upper()
            if up.startswith("WEEK"):
                cur_week = {"name": line, "days": []}
                weeks.append(cur_week)
                cur_day = None
            elif any(up.startswith(d) for d in WEEKDAYS) and cur_week is not None:
                day_name = next(d for d in WEEKDAYS if up.startswith(d))
                cur_day = {
                    "day": day_name.capitalize(),
                    "is_gym": "GYM DAY" in up,
                    "is_fast": "FAST" in up or "REST" in up,
                    "meals": [],
                    "note": "",
                    "totals": {},
                }
                cur_week["days"].append(cur_day)
            elif cur_day is not None and ("FAST" in up or "NO GYM" in up or "🚫" in line):
                cur_day["note"] = line
        elif tag == "tbl" and cur_day is not None:
            _parse_table(el, cur_day)

    return {"weeks": weeks}


def _parse_table(tbl: ET.Element, day: dict) -> None:
    for tr in tbl.iter(W + "tr"):
        cells = [_cell_text(tc) for tc in tr.findall(W + "tc")]
        if len(cells) < 5:
            continue
        first = cells[0].strip().upper()
        if first in ("TIME", "") and "MEAL" in cells[1].upper():
            continue  # header row
        if first.startswith("TOTAL"):
            day["totals"] = {"kcal": _num(cells[3]), "protein": _num(cells[4])}
            continue

        time_cell, meal, text, kcal, protein = cells[0], cells[1], cells[2], cells[3], cells[4]
        time_norm = " ".join(time_cell.split())
        m = SLOT_TIME_RE.match(time_norm)
        slot = (m.group(1) or "").strip(" -/") if m else time_norm
        time = (m.group(2) or "").strip() if m else ""
        day["meals"].append(
            {
                "slot": slot.strip(),
                "time": time or time_norm,
                "meal": meal.strip(),
                "text": text.strip(),
                "kcal": _num(kcal),
                "protein": _num(protein),
            }
        )


def main() -> None:
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data/Gym_Adjusted_4Week_VegFatLoss_Plan.docx")
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("config/plan.json")
    plan = parse_docx(src)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    n_days = sum(len(w["days"]) for w in plan["weeks"])
    n_meals = sum(len(d["meals"]) for w in plan["weeks"] for d in w["days"])
    print(f"Parsed {len(plan['weeks'])} weeks, {n_days} days, {n_meals} meals -> {out}")


if __name__ == "__main__":
    main()
