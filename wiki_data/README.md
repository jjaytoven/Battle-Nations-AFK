# Battle Nations unit and enemy stats

Stats for every unit (301 pages) and enemy (322 pages) on the
[Battle Nations Wiki](https://battlenations.miraheze.org), collected on 2026-12-29.
They're the starting point for a battle simulator and move planner.

## Files

| File | What's in it |
|---|---|
| `battle_nations_units.json` | The raw wiki text of all 623 pages, as downloaded. Nothing changed. |
| `unit_stats.json` | Everything parsed out of it: defenses per rank or level, resistances, immunities, blocking, and every weapon and attack. |
| `units.csv` | One row per unit rank (yours) or enemy level: HP, armor, defense, dodge, bravery, resistances. |
| `attacks.csv` | One row per attack: damage type and range, number of hits, offense, crit, range, line of fire, ammo, reload, cooldown, armor piercing, targets. |
| `parse_wiki.py` | Turns the raw file into the other three: `python parse_wiki.py battle_nations_units.json` |

## Notes

- **Your units** list stats for each rank (1 to 8, or fewer). **Enemies** list
  stats for each level they appear at, for example Raider Warrior at level 14 and 40.
- **Resistances** are the percentage of damage the unit takes: `90` means it takes 90%.
  For your units these are the max-rank values.
- **PvP stats** are skipped. Only PvE numbers are kept.
- **Attack areas** (which squares an attack hits) aren't in the wiki text, only as
  pictures. `area_image` names the picture for each attack, so the shapes can be
  read from them or entered by hand later.
- A few bosses with several phases (for example the Goliath Tank) list the same
  attack more than once with different numbers. Their rows are all kept.
- 42 pages have no attacks. They're faction overviews (Raiders, Sandworms, ...),
  walls and fences, civilians and similar.

## Refreshing

To pull newer wiki data, download the pages again into `battle_nations_units.json`
and rerun `parse_wiki.py`.

## License

The wiki's content is shared under
[CC BY-SA](https://creativecommons.org/licenses/by-sa/4.0/) by the Battle Nations
Wiki contributors. These files are a copy of that content, so they're under the
same license: credit the wiki and share changes under the same terms.
