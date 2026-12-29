#!/usr/bin/env python3
"""
Turn battle_nations_units.json (raw wiki pages) into battle stats tables.

    python parse_wiki.py battle_nations_units.json

Writes, next to the input file:
    unit_stats.json   every unit and enemy: defenses per rank/level, weapons, attacks
    units.csv         one row per unit (or enemy level)
    attacks.csv       one row per attack
"""
import csv
import json
import os
import re
import sys

STAT_TEMPLATES = {"HP": "hp", "Armor": "armor"}
DAMAGE_TYPES = ["Piercing", "Crushing", "Explosive", "Fire", "Cold", "ColdDamage"]


# ── a small MediaWiki template parser ───────────────────────────────
def parse_templates(text, start=0, end=None):
    """Find every {{Template|...}} in text[start:end], nested ones included."""
    end = len(text) if end is None else end
    found, i = [], start
    while True:
        i = text.find("{{", i, end)
        if i < 0:
            return found
        j = match_braces(text, i)
        if j < 0:
            return found
        found.append(make_template(text, i, j))
        i += 2                      # keep going inside it, so nested templates are found too


def match_braces(text, i):
    depth, k = 0, i
    while k < len(text) - 1:
        pair = text[k:k + 2]
        if pair == "{{":
            depth, k = depth + 1, k + 2
        elif pair == "}}":
            depth, k = depth - 1, k + 2
            if depth == 0:
                return k
        else:
            k += 1
    return -1


def split_top(body):
    """Split a template body on | that aren't inside nested {{ }} or [[ ]]."""
    parts, depth, cur, k = [], 0, [], 0
    while k < len(body):
        two = body[k:k + 2]
        if two in ("{{", "[["):
            depth += 1; cur.append(two); k += 2; continue
        if two in ("}}", "]]"):
            depth -= 1; cur.append(two); k += 2; continue
        if body[k] == "|" and depth == 0:
            parts.append("".join(cur)); cur = []; k += 1; continue
        cur.append(body[k]); k += 1
    parts.append("".join(cur))
    return parts


def make_template(text, i, j):
    parts = split_top(text[i + 2:j - 2])
    name = parts[0].strip()
    params, n = {}, 0
    for p in parts[1:]:
        if "=" in p and not p.strip().startswith("{{"):
            k, v = p.split("=", 1)
            params[k.strip().lower()] = v.strip()
        else:
            n += 1
            params[str(n)] = p.strip()
    return {"name": name, "params": params, "start": i, "end": j}


# ── cleaning values ──────────────────────────────────────────────────
def plain(value):
    """Wiki markup to plain text."""
    if value is None:
        return None
    v = re.sub(r"<br\s*/?>", "; ", value)
    v = re.sub(r"\{\{Infinite\}\}", "inf", v, flags=re.I)
    v = re.sub(r"\{\{\s*([A-Za-z ]+?)\s*\|([^{}]*)\}\}", r"\1 \2", v)   # {{Fire|90%}} -> Fire 90%
    v = re.sub(r"\{\{\s*([A-Za-z ]+?)\s*\}\}", r"\1", v)               # {{Stun}} -> Stun
    v = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", v)            # links
    v = re.sub(r"<[^>]+>", "", v)
    v = re.sub(r"'{2,}", "", v)
    return re.sub(r"\s+", " ", v).strip(" ;")


def number(value):
    if value is None:
        return None
    m = re.search(r"-?\d[\d,]*\.?\d*", plain(value))
    if not m:
        return None
    n = float(m.group().replace(",", ""))
    return int(n) if n.is_integer() else n


def per_rank(value):
    """'230; 255; 280' -> [230, 255, 280]"""
    if not value:
        return None
    out = [number(x) for x in plain(value).split(";")]
    return out if any(x is not None for x in out) else None


def defenses(value):
    """'{{HP|465}}<br>{{ColdDamage|80%}}...' -> {'hp': 465, 'cold': 80, ...}"""
    out = {}
    for name, arg in re.findall(r"\{\{\s*([A-Za-z]+)\s*\|\s*([^{}|]*)\}\}", value or ""):
        key = {"HP": "hp", "Armor": "armor", "ColdDamage": "cold"}.get(name, name.lower())
        out[key] = number(arg)
    return out


def damage(value):
    """'{{Piercing|22-26}}' -> ('Piercing', 22, 26)"""
    m = re.search(r"\{\{\s*([A-Za-z]+)\s*\|\s*(\d[\d,]*)\s*-\s*(\d[\d,]*)", value or "")
    if m:
        return m.group(1), number(m.group(2)), number(m.group(3))
    m = re.search(r"(\d[\d,]*)\s*-\s*(\d[\d,]*)", plain(value) or "")
    return (None, number(m.group(1)), number(m.group(2))) if m else (None, None, None)


# ── reading one page ─────────────────────────────────────────────────
def tab_titles(text):
    """Positions of tab titles: '|Natascha (Mow)=' and title="Level 14"."""
    marks = [(m.start(), m.group(1).strip()) for m in re.finditer(r'title="([^"]+)"', text)]
    marks += [(m.start(), m.group(1).strip()) for m in re.finditer(r"(?m)^\|?([^| =\n{}!][^|=\n{}]*?)=\s*$", text)]
    marks += [(m.start(), m.group(1).strip()) for m in re.finditer(r"\|-\|\s*([^=\n]+?)\s*=", text)]
    marks += [(m.start(), m.group(1).strip()) for m in re.finditer(r"(?m)^=+\s*(Level\s*\d+)[^=\n]*=+", text)]
    return sorted(marks)


def last_title_before(marks, pos, pattern=None):
    best = None
    for p, title in marks:
        if p > pos:
            break
        if pattern is None or re.search(pattern, title, re.I):
            best = title
    return best


def read_page(page):
    text = page["wikitext"]
    templates = parse_templates(text)
    marks = tab_titles(text)
    # PvP tabs repeat the unit with PvP numbers: skip from the tab to the next heading
    pvp = []
    for p, t in marks:
        if re.fullmatch(r"pvp", t, re.I):
            close = text.find("</tabber>", p)          # end of the PvE/PvP tabs
            if close < 0:
                heading = re.search(r"(?m)^==", text[p:])
                close = p + heading.start() if heading else len(text)
            pvp.append((p, close))
    in_pvp = lambda pos: any(a <= pos < b for a, b in pvp)

    unit = {"name": page["title"], "group": page["group"], "categories": page["categories"],
            "wiki_url": "https://battlenations.miraheze.org/wiki/" + page["title"].replace(" ", "_")}

    profile = next((t for t in templates if t["name"] in ("UnitProfile", "UnitInfobox")
                    and not in_pvp(t["start"])), None)
    if profile:
        p = profile["params"]
        unit["display_name"] = plain(p.get("name")) or page["title"]
        unit["short_name"] = plain(p.get("shortname"))
        unit["unit_type"] = plain(p.get("unit type") or p.get("ut"))
        unit["affiliation"] = plain(p.get("affiliation"))
        unit["blocking"] = plain(p.get("blocking"))
        unit["immunities"] = plain(p.get("immunities"))
        unit["level_required"] = number(p.get("unit level"))
        if p.get("hp defense"):
            unit["max_rank_hp_defense"] = defenses(p["hp defense"])
        if p.get("armor defense"):
            unit["max_rank_armor_defense"] = defenses(p["armor defense"])
        # enemies list their stats per level: enemylevel1, hp1, defense1, ...
        levels = []
        for n in [""] + [str(i) for i in range(1, 30)]:
            if f"enemylevel{n}" not in p and f"hp{n}" not in p:
                continue
            levels.append({k: number(p.get(f"{k}{n}")) for k in
                           ("enemylevel", "hp", "armor", "defense", "dodge", "bravery", "uv")})
        if levels:
            unit["levels"] = levels
        # enemies: base_fire_defense = 90 etc. (percent of damage taken)
        hp_def = {m.group(1): number(v) for k, v in p.items()
                  for m in [re.fullmatch(r"base_(\w+?)_defense", k)] if m}
        armor_def = {m.group(1): number(v) for k, v in p.items()
                     for m in [re.fullmatch(r"armor_(\w+?)_defense", k)] if m}
        if hp_def:
            unit["hp_defense"] = hp_def
        if armor_def:
            unit["armor_defense"] = armor_def
        # anything else on the infobox, raw, so nothing is lost
        unit["profile_raw"] = {k: plain(v) for k, v in p.items()}

    ranks = next((t for t in templates if t["name"] == "UnitRanksBox" and not in_pvp(t["start"])), None)
    if ranks:
        r = ranks["params"]
        unit["ranks"] = {k: per_rank(r.get(k)) for k in ("hp", "armor", "bravery", "defense", "dodge", "uv")}

    unit["weapons"] = []
    for w in templates:
        if w["name"] not in ("WeaponBoxTabber", "WeaponBox"):
            continue
        if in_pvp(w["start"]):
            continue
        wp = w["params"]
        weapon = {
            "tab": last_title_before(marks, w["start"]),
            "level": number(last_title_before(marks, w["start"], r"^level\s*\d+")),
            "slot": plain(wp.get("internal_name") or wp.get("game file name")),
            "ammo": "inf" if "infinite" in (wp.get("ammo") or "").lower() else number(wp.get("ammo")),
            "reload": number(wp.get("reload")),
            "attacks": [],
        }
        for a in parse_templates(text, w["start"] + 2, w["end"] - 2):
            if a["name"] not in ("AttackBox", "UnitAttackBox"):
                continue
            ap = a["params"]
            dtype, dmin, dmax = damage(ap.get("damage"))
            attack = {
                "name": plain(ap.get("name")) or last_title_before(marks, a["start"]),
                "damage_type": plain(ap.get("damagetype")) or dtype,
                "min_damage": number(ap.get("mindmg")) if ap.get("mindmg") else dmin,
                "max_damage": number(ap.get("maxdmg")) if ap.get("maxdmg") else dmax,
                "hits": number(ap.get("numattacks")) or 1,
                "offense": number(ap.get("baseoffense") or ap.get("offense")),
                "crit": number(ap.get("basecrit") or ap.get("crit")),
                "range": plain(ap.get("range")),
                "line_of_fire": plain(ap.get("lof")),
                "ammo_used": number(ap.get("ammoused")),
                "cooldown": number(ap.get("cooldown")),
                "prep_time": number(ap.get("preptime") or ap.get("prep")),
                "armor_piercing": number(ap.get("armorpiercing")),
                "targets": plain(ap.get("targets")),
                "rank_available": number(ap.get("rank")),
                "power_per_rank": per_rank(ap.get("power")),
                "accuracy_per_rank": per_rank(ap.get("accuracy")),
                "area_image": plain(ap.get("image")),
                "raw": {k: plain(v) for k, v in ap.items()},
            }
            weapon["attacks"].append(attack)
        unit["weapons"].append(weapon)
    return unit


# ── output ───────────────────────────────────────────────────────────
def main(path):
    pages = json.load(open(path, encoding="utf-8"))["pages"]
    units = [read_page(p) for p in pages]
    folder = os.path.dirname(os.path.abspath(path))

    with open(os.path.join(folder, "unit_stats.json"), "w", encoding="utf-8") as f:
        json.dump({"source": "https://battlenations.miraheze.org (CC BY-SA)", "units": units}, f, indent=1)

    with open(os.path.join(folder, "units.csv"), "w", newline="", encoding="utf-8") as f:
        out = csv.writer(f)
        out.writerow(["name", "group", "unit_type", "affiliation", "blocking", "immunities",
                      "rank_or_level", "hp", "armor", "defense", "dodge", "bravery",
                      "res_piercing", "res_crushing", "res_explosive", "res_fire", "res_cold"])
        for u in units:
            res = u.get("max_rank_hp_defense") or u.get("hp_defense") or {}
            resist = [res.get(k) for k in ("piercing", "crushing", "explosive", "fire", "cold")]
            base = [u["name"], u["group"], u.get("unit_type"), u.get("affiliation"),
                    u.get("blocking"), u.get("immunities")]
            if u.get("ranks") and u["ranks"].get("hp"):
                r = u["ranks"]
                for i, hp in enumerate(r["hp"]):
                    pick = lambda k: (r.get(k) or [None] * 99)[i] if r.get(k) and i < len(r[k]) else None
                    out.writerow(base + [f"rank {i + 1}", hp, pick("armor"), pick("defense"),
                                         pick("dodge"), pick("bravery")] + resist)
            for lv in u.get("levels", []):
                out.writerow(base + [f"level {lv['enemylevel']}", lv["hp"], lv["armor"], lv["defense"],
                                     lv["dodge"], lv["bravery"]] + resist)

    with open(os.path.join(folder, "attacks.csv"), "w", newline="", encoding="utf-8") as f:
        out = csv.writer(f)
        cols = ["damage_type", "min_damage", "max_damage", "hits", "offense", "crit", "range",
                "line_of_fire", "ammo_used", "cooldown", "prep_time", "armor_piercing", "targets",
                "rank_available"]
        out.writerow(["unit", "group", "level", "weapon", "ammo", "reload", "attack"] + cols + ["area_image"])
        for u in units:
            for w in u["weapons"]:
                for a in w["attacks"]:
                    out.writerow([u["name"], u["group"], w["level"], w["tab"], w["ammo"], w["reload"],
                                  a["name"]] + [a[c] for c in cols] + [a["area_image"]])
    print(f"{len(units)} pages -> unit_stats.json, units.csv, attacks.csv in {folder}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "battle_nations_units.json")
