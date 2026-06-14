"""Drive the Blinkit MCP locally to build your cart — no Claude Desktop needed.

It spawns the `blinkit-mcp` server over stdio, logs you in (you type the OTP
once; the session then persists), searches each item from `output/order_spec.json`,
adds it to your cart, shows the cart, and **stops before payment**. You open the
Blinkit app and pay.

Requires the `mcp` client library (`pip install -e ".[order]"`) and a local clone
of https://github.com/hereisSwapnil/blinkit-mcp.

    # 1. generate the cart
    python -m diet_planner order --days 3
    # 2. build it on Blinkit (point at your blinkit-mcp clone)
    set BLINKIT_MCP_DIR=E:/blinkit-mcp
    python -m diet_planner.blinkit_runner            # interactive product confirm
    python -m diet_planner.blinkit_runner --auto     # auto-pick best match

Nothing is ever paid for: this script never calls proceed_to_pay / pay_now.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys

from .planner import ROOT, load_settings

SPEC_PATH = ROOT / "output" / "order_spec.json"
# search() returns lines like: "[0] ID: prod_123 | Amul Tofu Firm 200g - ₹120"
SEARCH_LINE = re.compile(r"\[(\d+)\]\s*ID:\s*(\S+)\s*\|\s*(.+?)\s*-\s*([^\n]+)")


def _text(result) -> str:
    """Flatten an MCP tool result into plain text."""
    parts = []
    for block in getattr(result, "content", []) or []:
        parts.append(getattr(block, "text", str(block)))
    return "\n".join(parts).strip()


def _parse_products(text: str) -> list[dict]:
    return [
        {"index": int(i), "id": pid, "name": name.strip(), "price": price.strip()}
        for i, pid, name, price in SEARCH_LINE.findall(text)
    ]


def _best_match(products: list[dict], query: str) -> dict | None:
    if not products:
        return None
    tokens = [t for t in re.split(r"\W+", query.lower()) if len(t) > 2]
    scored = [(sum(t in p["name"].lower() for t in tokens), p) for p in products]
    scored.sort(key=lambda x: -x[0])
    return scored[0][1]


def _mcp_dir(settings: dict) -> str:
    d = os.environ.get("BLINKIT_MCP_DIR") or settings.get("blinkit", {}).get("mcp_dir")
    if not d:
        sys.exit("Set BLINKIT_MCP_DIR env var (or blinkit.mcp_dir in settings.json) "
                 "to your blinkit-mcp clone path.")
    if not os.path.isdir(d):
        sys.exit(f"BLINKIT_MCP_DIR not found: {d}")
    return d


async def run(auto: bool) -> None:
    try:
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
    except ImportError:
        sys.exit('Missing MCP client. Install with:  pip install -e ".[order]"')

    settings = load_settings()
    bk = settings.get("blinkit", {})
    if not SPEC_PATH.exists():
        sys.exit(f"{SPEC_PATH} missing. Run:  python -m diet_planner order --days 3")
    spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
    cart = spec["cart"]
    mcp_dir = _mcp_dir(settings)

    server = StdioServerParameters(
        command="uv",
        args=["run", "main.py"],
        cwd=mcp_dir,
        env={**os.environ, "HEADLESS": os.environ.get("HEADLESS", "false")},
    )

    print(f"Launching blinkit-mcp from {mcp_dir} ...")
    async with stdio_client(server) as (read, write):
        async with ClientSession(read, write) as s:
            await s.initialize()

            async def call(name, **args):
                return _text(await s.call_tool(name, args))

            # --- login ---------------------------------------------------------
            status = await call("check_login")
            print("Login status:", status)
            if "not" in status.lower() or "login" in status.lower() and "logged in" not in status.lower():
                phone = bk.get("phone") or input("Blinkit phone number: ").strip()
                print(await call("login", phone_number=phone))
                otp = input("Enter the OTP sent to your phone: ").strip()
                print(await call("enter_otp", otp=otp))

            # --- delivery address ---------------------------------------------
            print("\nSaved addresses:\n" + await call("get_addresses"))
            if bk.get("location"):
                print(await call("set_location", location_name=bk["location"]))
            idx = input("Address index to deliver to (Enter to keep current): ").strip()
            if idx:
                print(await call("select_address", index=int(idx)))

            # --- build the cart ------------------------------------------------
            print("\n=== Building cart (stops before payment) ===")
            added, skipped = 0, []
            for item in cart:
                q = item["query"]
                res = await call("search", query=q)
                products = _parse_products(res)
                if not products:
                    print(f"  ✗ {q}: no results"); skipped.append(q); continue

                if auto:
                    chosen = _best_match(products, item.get("label", q))
                else:
                    print(f"\n  Results for '{q}' (need {item['quantity']} ≈ {item['approx']}):")
                    for p in products[:6]:
                        print(f"    [{p['index']}] {p['name']} - {p['price']}")
                    pick = input(f"    pick index for {item['label']} (Enter=best, s=skip): ").strip()
                    if pick.lower() == "s":
                        skipped.append(q); continue
                    chosen = (next((p for p in products if p["index"] == int(pick)), None)
                              if pick else _best_match(products, item.get("label", q)))
                if not chosen:
                    skipped.append(q); continue

                out = await call("add_to_cart", item_id=chosen["id"], quantity=item["quantity"])
                print(f"  ✓ {item['label']}: +{item['quantity']}× {chosen['name']}  [{out[:40]}]")
                added += 1

            # --- review (no payment) ------------------------------------------
            print("\n=== Cart ===")
            print(await call("check_cart"))
            print(f"\nAdded {added} item(s)." + (f" Skipped: {', '.join(skipped)}" if skipped else ""))
            print("STOPPED before payment. Open the Blinkit app, review, and pay. 🛒")


def main(argv=None) -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="Build your Blinkit cart locally via blinkit-mcp")
    ap.add_argument("--auto", action="store_true", help="auto-pick the best match (no prompts)")
    args = ap.parse_args(argv)
    asyncio.run(run(args.auto))


if __name__ == "__main__":
    main()
