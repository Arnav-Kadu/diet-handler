"""Aggregate perishable ingredients over an N-day window into a Blinkit order."""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta

from . import catalog
from .planner import DayPosition, position_for


def build_order(start: date, days: int, settings=None, plan=None) -> dict:
    """Aggregate Blinkit-class ingredients for `days` days starting at `start`."""
    totals: dict[str, float] = defaultdict(float)
    covered: list[DayPosition] = []
    for offset in range(days):
        on = start + timedelta(days=offset)
        pos = position_for(on, settings, plan)
        covered.append(pos)
        for meal in pos.day["meals"]:
            for ing in catalog.extract(meal["text"]):
                if ing["category"] == catalog.BLINKIT:
                    totals[ing["key"]] += ing["qty"]

    items = [catalog.packs_for(k, v) for k, v in totals.items()]
    items.sort(key=lambda x: (x["unit"] == "pcs", x["label"]))
    return {
        "window": {
            "from": start.isoformat(),
            "to": (start + timedelta(days=days - 1)).isoformat(),
            "days": days,
            "covers": [f"{p.on.isoformat()} ({p.label})" for p in covered],
        },
        "items": items,
    }


def order_spec(order: dict) -> dict:
    """Trim to the fields the Blinkit MCP needs (search term + quantity)."""
    return {
        "window": order["window"],
        "cart": [
            {
                "search": it["search"],
                "label": it["label"],
                "quantity": it["packs"],
                "approx": f"{it['order_qty']}{'' if it['unit'] == 'pcs' else it['unit']}",
                "note": it["note"],
            }
            for it in order["items"]
        ],
    }


# --- rendering -----------------------------------------------------------------
def render_order_md(order: dict) -> str:
    w = order["window"]
    lines = [
        f"# 🛒 Blinkit order — {w['from']} → {w['to']} ({w['days']} days)",
        "",
        "_Perishables only. Dry/bulk goods (dal, rice, whey, soya, nuts) come from your monthly D-Mart run._",
        "",
        "| Item | Need | Order | Blinkit search |",
        "| --- | --- | --- | --- |",
    ]
    for it in order["items"]:
        unit = "" if it["unit"] == "pcs" else it["unit"]
        need = f"{it['needed_qty']:g}{unit}"
        qty = f"{it['packs']}× ({it['order_qty']}{unit})" if it["unit"] != "pcs" else f"{it['packs']} pcs"
        lines.append(f"| {it['label']} | {need} | {qty} | `{it['search']}` |")
    lines += ["", "**Covers:** " + "; ".join(w["covers"])]
    return "\n".join(lines)


def render_claude_prompt(order: dict, settings: dict) -> str:
    bk = settings.get("blinkit", {})
    cart = "\n".join(
        f"  {i+1}. {it['search']} — qty {it['packs']} (~{it['order_qty']}"
        f"{'' if it['unit']=='pcs' else it['unit']})  [{it['label']}]"
        for i, it in enumerate(order["items"])
    )
    return f"""\
You are operating the **blinkit-mcp** server. Build my grocery cart for the next \
{order['window']['days']} days, then STOP at checkout so I can review and pay myself.

Steps:
1. Call `check_login`. If not logged in, `login` with phone {bk.get('phone') or '<my phone>'} \
and ask me for the OTP, then `enter_otp`.
2. `set_location` to "{bk.get('location','Nagpur')}" {('('+bk['address_hint']+')') if bk.get('address_hint') else ''}.
3. For each item below: `search` the term, pick the best low-fat/firm/fresh match, \
then `add_to_cart` with the listed quantity.
4. `check_cart` and show me the cart contents and total.
5. STOP. Do not call `proceed_to_pay` or `pay_now` — I will review and pay in the app.

Items to add:
{cart}
"""
