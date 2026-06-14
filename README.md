# 🥗 diet-handler

> ## ⚠️ Status: original goal not achievable — partially failed project
>
> The idea was a system that would **order groceries fully on my behalf**, hands-off,
> so I'd never have to think about it. **That isn't possible**, because **Blinkit has
> no official/direct API or MCP** for placing orders. The only available option is an
> unofficial browser-automation MCP that still requires **manual steps every time**:
> a **phone+OTP login** and **UPI payment approval on your phone**. Those can't be
> automated away (and shouldn't be — they're account security), and they can't run in
> the cloud (GitHub Actions). An API key does **not** fix this — the blocker is
> Blinkit's login/payment, not AI.
>
> So this repo ended up as a **diet tracker + shopping-list/cart builder**, not an
> auto-orderer. The planning is automatic; the actual ordering still has manual steps.
> Given that, ordering by hand is honestly about as easy. Kept here for reference.
>
> **What works vs what doesn't:**
> - ✅ **Local setup works** — run it on your machine to build the cart, then pay in
>   the app. Use it **directly and locally** (see [Placing the order](#placing-the-order)).
> - ❌ **The GitHub setup does not order for you** — a cloud runner can't log in, can't
>   get your OTP, and can't approve UPI. **Don't try to automate ordering via GitHub.**
>   (The daily-reminder workflow still works, but ordering must be done locally.)

Tracks where you are in a **4-week vegetarian fat-loss plan** and auto-builds a
**Blinkit perishable order** for the next few days — the paneer, tofu, Greek
yogurt, milk and fresh produce you don't keep stocked. Dry/bulk goods (dals,
rice, whey, soya, nuts, spices) are intentionally left out — those come from
your monthly D-Mart run.

It runs two ways:

- **GitHub Actions** (the cloud part) — every morning it posts an issue with
  today's meals + macros, and on *order days* the Blinkit shopping list plus a
  ready-to-paste prompt for the Blinkit MCP.
- **Locally** — a small CLI, and the actual cart-building via the
  [`blinkit-mcp`](https://github.com/hereisSwapnil/blinkit-mcp) server in Claude
  Desktop.

## ⚠️ Important reality check on "auto-ordering"

The Blinkit MCP is **browser automation** (Playwright) that needs **phone+OTP
login** and **UPI payment approval on your phone**. Because of that:

- It must run **on your machine** with a logged-in session and your phone handy.
- It **cannot place a real paid order unattended inside GitHub Actions** — a
  cloud runner has no logged-in session and no way to type the OTP or approve
  the UPI prompt.

So this project splits the job cleanly:

| Part | Where it runs | What it does |
| --- | --- | --- |
| Decide day + build list | GitHub Actions / CLI | fully automatic |
| Add items to cart | Claude Desktop + blinkit-mcp (local) | semi-automatic |
| **Pay** | **You, in the Blinkit app** | manual on purpose |

The cart is built for you and **stops at checkout** — you review and tap pay.

## Layout

```
config/
  plan.json        # parsed diet plan (generated from the DOCX)
  settings.json    # start_date, order cadence, Blinkit location/phone
data/
  Gym_Adjusted_4Week_VegFatLoss_Plan.docx
src/diet_planner/
  plan_parser.py   # DOCX -> plan.json (stdlib only)
  catalog.py       # ingredient classifier (Blinkit vs pantry) + quantities
  planner.py       # "what day am I on" from start_date
  shopping.py      # aggregate perishables into a pack-rounded order
  cli.py           # the CLI
output/            # generated briefs / order spec / Claude prompt (gitignored)
.github/workflows/daily-brief.yml
```

## Setup

Needs **Python 3.12+** only — no dependencies.

```bash
pip install -e .          # optional: gives you a `diet` command
# or just run with: PYTHONPATH=src python -m diet_planner ...
```

Edit `config/settings.json`:

```json
{
  "name": "Vedant",
  "start_date": "2026-06-15",   // the Monday you start week 1 (keep it a Monday)
  "order_cadence_days": 3,      // restock perishables every N days
  "blinkit": { "phone": "98XXXXXXXX", "location": "Nagpur", "address_hint": "" }
}
```

The plan repeats Week 1→4 then loops. Day-of-week comes from the real calendar
(so Saturday stays the rest/fast day); the week number advances every 7 days
from `start_date`.

## CLI

```bash
diet status                       # where am I in the plan today
diet today                        # today's meals, timings, macros
diet today --date 2026-06-20
diet shopping --days 3            # perishable list for the next 3 days
diet order --days 3               # write order_spec.json + claude_prompt.txt
diet brief                        # combined daily brief (used by CI)
diet regen-plan                   # re-parse the DOCX after editing it
```

(Without `pip install -e .`, prefix with `PYTHONPATH=src python -m diet_planner`.)

## Placing the order

Both methods build the cart and **stop before payment** — you pay in the Blinkit
app. The order itself runs **on your machine** (the MCP needs a logged-in
browser session + your phone for the OTP and UPI). It cannot run in GitHub
Actions, and an Anthropic API key does not change that — the blocker is Blinkit
login/payment, not AI.

First clone the Blinkit MCP once (Python 3.12+, `uv`, Playwright/Chromium):

```bash
git clone https://github.com/hereisSwapnil/blinkit-mcp.git
cd blinkit-mcp && uv sync && uv run playwright install chromium
```

### Option 1 — direct local runner (no Claude Desktop, no API key) ⭐

```bash
pip install -e ".[order]"            # adds the mcp client library
diet order --days 3                  # generate output/order_spec.json
# point at your clone (or set blinkit.mcp_dir in settings.json)
export BLINKIT_MCP_DIR=/path/to/blinkit-mcp     # Windows: set BLINKIT_MCP_DIR=E:/blinkit-mcp
python -m diet_planner.blinkit_runner           # interactive: confirm each product
python -m diet_planner.blinkit_runner --auto    # auto-pick the best match
```

It launches the MCP, logs you in (type the OTP once — the session then
persists), searches each item, adds it to your cart, prints the cart, and stops.
No Anthropic API key is involved; product matching is done by simple keyword
scoring (e.g. it picks "low fat paneer" over plain paneer).

### Option 2 — Claude Desktop (if you use it)

1. Register the MCP in `claude_desktop_config.json`:

   ```json
   {
     "mcpServers": {
       "blinkit-mcp": {
         "command": "uv",
         "args": ["run", "main.py"],
         "cwd": "C:/path/to/blinkit-mcp",
         "env": { "HEADLESS": "false" }
       }
     }
   }
   ```
2. Run `diet order --days 3` (writes `output/claude_prompt.txt`).
3. Paste that prompt into Claude Desktop. Claude logs in (you give the OTP),
   sets location, searches each item, adds it to the cart — then **stops**.
4. Open the Blinkit app, review the cart, and pay.

## GitHub Actions

`.github/workflows/daily-brief.yml` runs daily at **07:00 IST** (and on demand
via **Run workflow**). It posts an issue titled e.g.
`🍽️ 2026-06-20 — Friday · 🛒 order day` containing today's meals and, on order
days, the Blinkit list + the copy-paste MCP prompt. Uses the built-in
`GITHUB_TOKEN` — no secrets to configure.

Manual run inputs: `date` (override) and `force_order` (include the order even
if it isn't an order day).

## Customising the food classification

`src/diet_planner/catalog.py` decides what's a Blinkit perishable vs a pantry
item, with pack sizes and Blinkit search terms. Tweak there if you want to add
items or change what gets auto-ordered. After editing the DOCX, run
`diet regen-plan`.
