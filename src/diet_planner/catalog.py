"""Ingredient catalog + extractor.

Decides which foods in the plan are *perishable / quick-commerce* items worth
ordering on Blinkit every few days (paneer, tofu, yogurt, milk, fresh produce)
versus *pantry / bulk* dry goods you buy monthly at D-Mart (dals, rice, whey,
soya, nuts, spices). Only BLINKIT items end up in the auto-generated order.

For each ingredient we extract a quantity from free-text meal descriptions like
"Paneer 100g (air fryer grilled)" or "Greek yogurt 200g + 1 scoop whey".
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

BLINKIT = "blinkit"   # perishable / order every few days
PANTRY = "pantry"     # dry/bulk, bought monthly elsewhere -> never auto-ordered

# Units normalised to a base for summing.
WEIGHT_UNITS = {"g": 1, "kg": 1000, "ml": 1, "l": 1000}


@dataclass
class Ingredient:
    key: str
    label: str
    category: str
    unit: str                 # "g", "ml" or "pcs"
    pack: float               # one Blinkit pack/unit in `unit`
    search: str = ""          # Blinkit search term
    aliases: list[str] = field(default_factory=list)
    default_qty: float = 0.0  # assumed amount when mentioned without a number
    note: str = ""

    def alias_re(self) -> re.Pattern:
        alts = sorted(self.aliases, key=len, reverse=True)
        return re.compile("|".join(re.escape(a) for a in alts), re.IGNORECASE)


# --- Perishable / Blinkit items -------------------------------------------------
_ITEMS: list[Ingredient] = [
    Ingredient("paneer", "Paneer (low fat)", BLINKIT, "g", 200,
               search="low fat paneer", default_qty=100,
               aliases=["paneer"]),
    Ingredient("tofu", "Tofu (firm)", BLINKIT, "g", 200,
               search="firm tofu", default_qty=200,
               aliases=["tofu"]),
    Ingredient("greek_yogurt", "Greek yogurt / hung curd", BLINKIT, "g", 400,
               search="greek yogurt", default_qty=150,
               aliases=["greek yogurt", "hung curd", "yogurt parfait"]),
    Ingredient("curd", "Curd / dahi (for raita)", BLINKIT, "g", 400,
               search="curd dahi", default_qty=150,
               aliases=["raita", "curd"]),
    Ingredient("milk", "Toned milk", BLINKIT, "ml", 500,
               search="toned milk", default_qty=200,
               aliases=["toned milk", "milk"]),
    Ingredient("almond_milk", "Almond milk", BLINKIT, "ml", 1000,
               search="almond milk", default_qty=150,
               aliases=["almond milk"]),
    Ingredient("banana", "Banana", BLINKIT, "pcs", 1,
               search="banana", default_qty=1,
               aliases=["banana"]),
    Ingredient("apple", "Apple", BLINKIT, "pcs", 1,
               search="apple", default_qty=1,
               aliases=["apple"]),
    Ingredient("berries", "Mixed berries", BLINKIT, "g", 100,
               search="frozen mixed berries", default_qty=100,
               aliases=["mixed berries", "berries"]),
    Ingredient("broccoli", "Broccoli", BLINKIT, "g", 250,
               search="broccoli", default_qty=200,
               aliases=["broccoli"]),
    Ingredient("bell_pepper", "Bell pepper / capsicum", BLINKIT, "pcs", 1,
               search="capsicum bell pepper", default_qty=1,
               aliases=["bell pepper", "capsicum"]),
    Ingredient("spinach", "Spinach / palak", BLINKIT, "g", 250,
               search="spinach palak", default_qty=150,
               aliases=["spinach", "palak"]),
    Ingredient("cucumber", "Cucumber", BLINKIT, "pcs", 1,
               search="cucumber", default_qty=1,
               aliases=["cucumber"]),
    Ingredient("onion", "Onion", BLINKIT, "g", 500,
               search="onion", default_qty=100,
               aliases=["onion"]),
    Ingredient("edamame", "Edamame", BLINKIT, "g", 200,
               search="frozen edamame", default_qty=150,
               aliases=["edamame"]),
    Ingredient("lemon", "Lemon", BLINKIT, "pcs", 1,
               search="lemon", default_qty=1,
               aliases=["lemon"]),
    Ingredient("mixed_veg", "Mixed/stir-fry vegetables", BLINKIT, "g", 500,
               search="mixed vegetables", default_qty=200,
               note="generic fresh veg for stir-fries",
               aliases=["stir-fry veggies", "stir fry veggies", "stir-fry vegetables",
                        "mixed veg", "mixed veggies", "mixed stir fry veggies",
                        "stir fry spinach", "veggies"]),
    Ingredient("mint", "Mint / coriander (chutney)", BLINKIT, "pcs", 1,
               search="mint coriander leaves", default_qty=1,
               aliases=["mint chutney", "green chutney", "mint", "coriander"]),

    # --- Pantry / bulk (never auto-ordered) ------------------------------------
    Ingredient("soya", "Soya chunks", PANTRY, "g", 200, aliases=["soya chunk", "soya nuggets", "soya keema", "soya matar", "soya", "soya bhurji"]),
    Ingredient("moong_dal", "Moong dal", PANTRY, "g", 500, aliases=["moong dal"]),
    Ingredient("masoor_dal", "Masoor dal", PANTRY, "g", 500, aliases=["masoor dal"]),
    Ingredient("dal", "Dal (generic)", PANTRY, "g", 500, aliases=["dal"]),
    Ingredient("rajma", "Rajma (kidney beans)", PANTRY, "g", 500, aliases=["rajma", "kidney beans"]),
    Ingredient("chickpeas", "Chickpeas / chana", PANTRY, "g", 500, aliases=["chickpea", "chickpeas", "chana"]),
    Ingredient("brown_rice", "Brown rice", PANTRY, "g", 1000, aliases=["brown rice"]),
    Ingredient("atta", "Whole wheat flour (chapati)", PANTRY, "pcs", 1, aliases=["whole wheat chapati", "chapati"]),
    Ingredient("besan", "Besan", PANTRY, "g", 500, aliases=["besan cheela", "besan", "cheela", "chilla"]),
    Ingredient("oats", "Oats", PANTRY, "g", 1000, aliases=["overnight oats", "oats"]),
    Ingredient("whey", "Whey protein", PANTRY, "g", 1000, aliases=["whey protein", "whey shake", "whey"]),
    Ingredient("chia", "Chia seeds", PANTRY, "g", 200, aliases=["chia seeds", "chia"]),
    Ingredient("almonds", "Almonds", PANTRY, "pcs", 1, aliases=["almonds", "almond"]),
    Ingredient("walnuts", "Walnuts", PANTRY, "pcs", 1, aliases=["walnuts", "walnut"]),
    Ingredient("peanut_butter", "Peanut butter", PANTRY, "g", 500, aliases=["peanut butter"]),
    Ingredient("honey", "Honey", PANTRY, "g", 500, aliases=["honey"]),
    Ingredient("coffee", "Black coffee", PANTRY, "g", 200, aliases=["black coffee", "coffee"]),
    Ingredient("green_tea", "Green tea", PANTRY, "pcs", 1, aliases=["green tea"]),
]

BY_KEY = {i.key: i for i in _ITEMS}


def _qty_for(text: str, ing: Ingredient, m: re.Match) -> tuple[float, bool]:
    """Return (quantity_in_base_unit, explicit?) for one alias match."""
    s, e = m.start(), m.end()
    around = text[max(0, s - 14): e + 14]
    after = text[s: e + 14]
    before = text[max(0, s - 14): e]

    if ing.unit in ("g", "ml"):
        for span in (after, before, around):
            wm = re.search(r"(\d+(?:\.\d+)?)\s*(kg|g|ml|l)\b", span, re.IGNORECASE)
            if wm:
                return float(wm.group(1)) * WEIGHT_UNITS[wm.group(2).lower()], True
        return ing.default_qty, False

    # count items (pcs): "1 banana", "x2", "2 chapati", "10 almonds"
    cm = re.search(r"(\d+)\s*(?:x\s*)?$", before) or re.search(r"^\s*x?\s*(\d+)", after)
    if cm:
        return float(cm.group(1)), True
    return ing.default_qty, False


def extract(text: str) -> list[dict]:
    """Extract ingredient quantities from a meal description."""
    found: dict[str, dict] = {}
    for ing in _ITEMS:
        m = ing.alias_re().search(text)
        if not m:
            continue
        pre = text[max(0, m.start() - 9): m.start()].lower().strip(" ,(")
        if pre.endswith("no") or pre.endswith("without"):
            continue  # "no milk", "no sugar"
        if ing.key == "milk" and pre.endswith("almond"):
            continue  # part of "almond milk"
        qty, explicit = _qty_for(text, ing, m)
        found[ing.key] = {
            "key": ing.key,
            "label": ing.label,
            "category": ing.category,
            "unit": ing.unit,
            "qty": qty,
            "explicit": explicit,
        }
    # "dal" is redundant if a specific dal already matched
    if found.get("dal") and (found.get("moong_dal") or found.get("masoor_dal")):
        found.pop("dal", None)
    return list(found.values())


def packs_for(key: str, total_qty: float) -> dict:
    """Round an aggregated quantity up to whole Blinkit packs."""
    ing = BY_KEY[key]
    packs = max(1, math.ceil(total_qty / ing.pack)) if total_qty > 0 else 0
    return {
        "key": key,
        "label": ing.label,
        "search": ing.search,
        "unit": ing.unit,
        "needed_qty": round(total_qty, 1),
        "pack": ing.pack,
        "packs": packs,
        "order_qty": packs * ing.pack if ing.unit != "pcs" else packs,
        "note": ing.note,
    }
