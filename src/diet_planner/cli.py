"""Command-line interface for the diet planner.

    python -m diet_planner today
    python -m diet_planner shopping --days 3
    python -m diet_planner order --days 3
"""
from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

from . import shopping
from .planner import ROOT, load_plan, load_settings, position_for, today_ist

OUTPUT = ROOT / "output"


def _resolve_date(s: str | None) -> date:
    return date.fromisoformat(s) if s else today_ist()


def render_day_md(pos) -> str:
    d = pos.day
    tags = []
    if d.get("is_gym"):
        tags.append("🏋️ Gym day")
    if d.get("is_fast"):
        tags.append("🚫 Rest + 16:8 fast")
    t = d.get("totals", {})
    lines = [
        f"# 🍽️ {pos.on.isoformat()} — {pos.label}",
        "",
        ("**" + " · ".join(tags) + "**") if tags else "",
        f"Target: ~{t.get('kcal','?')} kcal · {t.get('protein','?')}g protein",
        "",
        "| Time | Meal | What to eat | kcal | protein |",
        "| --- | --- | --- | --- | --- |",
    ]
    for m in d["meals"]:
        lines.append(
            f"| {m['time']} | {m['meal']} | {m['text']} | {m.get('kcal','')} | "
            f"{(str(m['protein'])+'g') if m.get('protein') is not None else ''} |"
        )
    return "\n".join(x for x in lines if x is not None)


def cmd_status(args) -> None:
    pos = position_for(_resolve_date(args.date))
    s = load_settings()
    print(f"📅 {pos.on.isoformat()}  (start: {s['start_date']}, cadence: {s['order_cadence_days']}d)")
    print(f"   You are on: {pos.label}")
    print(f"   {'🏋️ Gym day' if pos.day.get('is_gym') else ''}"
          f"{'  🚫 Rest+Fast day' if pos.day.get('is_fast') else ''}")


def cmd_today(args) -> None:
    pos = position_for(_resolve_date(args.date))
    md = render_day_md(pos)
    print(md)
    if args.out:
        Path(args.out).write_text(md, encoding="utf-8")


def cmd_shopping(args) -> None:
    s = load_settings()
    days = args.days or s["order_cadence_days"]
    order = shopping.build_order(_resolve_date(args.date), days, s)
    md = shopping.render_order_md(order)
    print(md)
    if args.out:
        Path(args.out).write_text(md, encoding="utf-8")


def cmd_order(args) -> None:
    s = load_settings()
    days = args.days or s["order_cadence_days"]
    order = shopping.build_order(_resolve_date(args.date), days, s)
    OUTPUT.mkdir(exist_ok=True)
    spec = shopping.order_spec(order)
    prompt = shopping.render_claude_prompt(order, s)
    (OUTPUT / "order_spec.json").write_text(json.dumps(spec, indent=2, ensure_ascii=False), encoding="utf-8")
    (OUTPUT / "claude_prompt.txt").write_text(prompt, encoding="utf-8")
    (OUTPUT / "order.md").write_text(shopping.render_order_md(order), encoding="utf-8")
    print(shopping.render_order_md(order))
    print("\n--- Wrote ---")
    print(f"  {OUTPUT/'order_spec.json'}   (machine-readable cart)")
    print(f"  {OUTPUT/'claude_prompt.txt'} (paste into Claude Desktop w/ blinkit-mcp)")
    print(f"  {OUTPUT/'order.md'}")
    print("\nNext: open Claude Desktop (blinkit-mcp configured) and paste claude_prompt.txt.")


def _order_due(on: date, s: dict) -> bool:
    start = date.fromisoformat(s["start_date"])
    days_since = (on - start).days
    return days_since >= 0 and days_since % s["order_cadence_days"] == 0


def cmd_brief(args) -> None:
    """One markdown brief for the daily GitHub reminder: today's meals + order if due."""
    s = load_settings()
    on = _resolve_date(args.date)
    pos = position_for(on)
    parts = [render_day_md(pos)]
    due = _order_due(on, s)
    if due or args.force_order:
        days = args.days or s["order_cadence_days"]
        order = shopping.build_order(on, days, s)
        OUTPUT.mkdir(exist_ok=True)
        (OUTPUT / "order_spec.json").write_text(
            json.dumps(shopping.order_spec(order), indent=2, ensure_ascii=False), encoding="utf-8")
        (OUTPUT / "claude_prompt.txt").write_text(
            shopping.render_claude_prompt(order, s), encoding="utf-8")
        parts += [
            "\n---\n",
            "## 🛒 Order day — restock perishables",
            shopping.render_order_md(order),
            "\n<details><summary>Copy-paste prompt for Claude Desktop (blinkit-mcp)</summary>\n",
            "```\n" + shopping.render_claude_prompt(order, s) + "\n```",
            "\n</details>",
        ]
    else:
        parts.append("\n_No grocery order due today. Next restock per your "
                     f"{s['order_cadence_days']}-day cadence._")
    md = "\n".join(parts)
    OUTPUT.mkdir(exist_ok=True)
    (OUTPUT / "brief.md").write_text(md, encoding="utf-8")
    title = f"🍽️ {on.isoformat()} — {pos.day['day']}" + (" · 🛒 order day" if due else "")
    (OUTPUT / "brief_title.txt").write_text(title, encoding="utf-8")
    print(md)


def cmd_regen(args) -> None:
    from . import plan_parser
    src = ROOT / "data" / "Gym_Adjusted_4Week_VegFatLoss_Plan.docx"
    plan = plan_parser.parse_docx(src)
    (ROOT / "config" / "plan.json").write_text(
        json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Regenerated config/plan.json")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="diet_planner", description="Diet plan tracker + Blinkit order generator")
    sub = p.add_subparsers(dest="cmd", required=True)

    def add_date(sp):
        sp.add_argument("--date", help="YYYY-MM-DD (default: today IST)")

    sp = sub.add_parser("status", help="show where you are in the plan")
    add_date(sp); sp.set_defaults(func=cmd_status)

    sp = sub.add_parser("today", help="show today's meals/timings/macros")
    add_date(sp); sp.add_argument("--out"); sp.set_defaults(func=cmd_today)

    sp = sub.add_parser("shopping", help="show the Blinkit perishable list")
    add_date(sp); sp.add_argument("--days", type=int); sp.add_argument("--out")
    sp.set_defaults(func=cmd_shopping)

    sp = sub.add_parser("order", help="generate cart spec + Claude prompt for blinkit-mcp")
    add_date(sp); sp.add_argument("--days", type=int); sp.set_defaults(func=cmd_order)

    sp = sub.add_parser("brief", help="daily brief (meals + order if due) for CI reminder")
    add_date(sp); sp.add_argument("--days", type=int)
    sp.add_argument("--force-order", action="store_true", help="include order even if not due")
    sp.set_defaults(func=cmd_brief)

    sp = sub.add_parser("regen-plan", help="re-parse the DOCX into plan.json")
    sp.set_defaults(func=cmd_regen)
    return p


def main(argv=None) -> None:
    try:  # emojis on Windows consoles
        import sys
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    args = build_parser().parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
