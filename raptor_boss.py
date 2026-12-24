#!/usr/bin/env python3
# pip install pyautogui opencv-python numpy pillow
"""
Battle Nations - Raptor Nest boss farming

Looks through the wave previews of each Raptor Nest raid. No purple boss raptor:
retreat and attack again. Boss there: place the army (ranged frag, 4 heavies,
2 demolishers), fight, and count the 10,000 SP. Stops at the pooled SP limit.

Start it with the game full screen, either on the Raptor Nest map or on a raid's
wave preview screen. Turn ON the green repeat switch on the Victory window.

    python raptor_boss.py              run the bot
    python raptor_boss.py --sp 30000   SP already pooled before starting
    python raptor_boss.py --check      click nothing, save check.png of what the bot sees

SP farmed so far is saved in raptor_sp.txt, so stopping and starting again keeps
counting. Use --sp to correct it (--sp 0 to start over).

Stop: slam the mouse into a corner of the screen, or Ctrl+C in the terminal.
"""

import os
import sys
import time

import cv2 as cv
import numpy as np
import pyautogui

# ─── CONFIG ──────────────────────────────────────────────────────────
# All coordinates are for a 1280x800 picture of the game. They are scaled to
# your real screen automatically.
REF_W, REF_H = 1280, 800

SP_LIMIT    = 250_000
SP_PER_BOSS = 10_000

# Wave preview screen
FIGHT_BUTTON   = (1193, 513)
WAVE_PREV      = (500, 32)      # orange arrows beside "Wave 1 of 3"
WAVE_NEXT      = (773, 32)
RETREAT_FLAG   = (45, 145)      # white flag, top left
RETREAT_BUTTON = (95, 151)      # "Retreat!" that slides out after clicking the flag
UNIT_BAR_Y     = 755            # middle of the unit bar along the bottom

# Raptor Nest map
MAP_ATTACK  = (1232, 752)       # green "Attack" button, bottom right
CONFIRM_YES = (666, 430)        # green tick

# After a battle
VICTORY_OKAY = (835, 531)
SKILL_OKAY   = (795, 637)

# In battle
PASS_BUTTON   = (74, 216)
PARK_MOUSE    = (1000, 620)     # empty ground, off the units and the unit bar
FRONT_MIDDLE  = (718, 328)      # enemy front row, middle square
MIDDLE_MIDDLE = (822, 277)      # enemy middle row, middle square

FRAG_ATTACK_2    = (381, 748)
HEAVY_ATTACK_1   = (317, 748)
CRUSHER_ATTACK_3 = (542, 748)

# Army to place, in this order (the game puts each one in the next free square).
ARMY = [("frag", 1), ("heavy", 4), ("demolisher", 2)]

# Where each unit ends up in the raid, and what its name panel says
UNITS = {
    "Ranged frag":         ((535, 375), "frag"),
    "Heavy 1 (far right)": ((785, 450), "heavy"),
    "Heavy 2":             ((680, 395), "heavy"),
    "Heavy 3":             ((445, 250), "heavy"),
    "Heavy 4 (far left)":  ((365, 240), "heavy"),
    "Crusher 1 (front)":   ((560, 470), "demolisher"),
    "Crusher 2 (back)":    ((440, 430), "demolisher"),
}
FRAG = "Ranged frag"
HEAVIES = [name for name in UNITS if name.startswith("Heavy")]
CRUSHERS = [name for name in UNITS if name.startswith("Crusher")]

# Ammo, reload and cooldown (in turns) from battlenations.miraheze.org
ATTACKS = {
    #                   icon              ammo  reload  cooldown
    "Scattershot":   (FRAG_ATTACK_2,    3,    2,      2),
    "Mow Down":      (HEAVY_ATTACK_1,   2,    5,      2),
    "Earthquake":    (CRUSHER_ATTACK_3, None, 0,      6),
}
DEFAULT_ATTACKS = ("Mow Down",)  # already selected when you click the unit

# Centre of each square in the enemy front row, left to right
FRONT_ROW = [(511, 225), (615, 277), (718, 328), (822, 380), (926, 432)]
ROCK_SQUARES = {f"front row {n}": square for n, square in enumerate(FRONT_ROW, start=1)}
ROCK_SQUARES.update({"middle row 2": (719, 225), "middle row 3": (822, 277), "middle row 4": (926, 328)})
ROCKS = {
    "rock_small.png":  (-28, -38),
    "rock_medium.png": (-51, -60),
    "rock_tall.png":   (-62, -69),
    "rock_big.png":    (-54, -89),
}
ROCK_CONFIDENCE = 0.6

BOSS_PIXELS     = 400   # purple pixels needed to count as the boss (boss ~1100, none ~10)
ICON_CONFIDENCE = 0.8

SCAN_INTERVAL = 0.3
CLICK_DELAY   = 0.4
WAVE_DELAY    = 1.0     # after flipping a wave preview
PLACE_DELAY   = 0.8     # after placing a unit
SETTLE_DELAY  = 0.5
ATTACK_WAIT   = 3
STUCK_TIMEOUT = 90
MAX_PASSES    = 5
# ─────────────────────────────────────────────────────────────────────

HERE = os.path.dirname(os.path.abspath(__file__))
IMAGES = os.path.join(HERE, "raid_images")
SP_FILE = os.path.join(HERE, "raptor_sp.txt")


def load(path, flags=cv.IMREAD_COLOR):
    img = cv.imread(path, flags)
    if img is None:
        sys.exit(f"Missing {path} - keep the raid_images folder and rock pictures next to this script")
    return img


def load_rocks():
    rocks = []
    for name, offset in ROCKS.items():
        img = load(os.path.join(HERE, name), cv.IMREAD_UNCHANGED)
        rocks.append((name, img[:, :, :3], cv.merge([img[:, :, 3]] * 3), offset))
    return rocks


TEMPLATES = {}


def template(name):
    if name not in TEMPLATES:
        TEMPLATES[name] = load(os.path.join(IMAGES, name + ".png"))
    return TEMPLATES[name]


def grab():
    """Screenshot as a 1280x800 OpenCV image."""
    shot = cv.cvtColor(np.array(pyautogui.screenshot().convert("RGB")), cv.COLOR_RGB2BGR)
    return cv.resize(shot, (REF_W, REF_H), interpolation=cv.INTER_AREA)


def to_screen(pos):
    screen_w, screen_h = pyautogui.size()
    return pos[0] * screen_w / REF_W, pos[1] * screen_h / REF_H


def click(pos):
    pyautogui.moveTo(*to_screen(pos), duration=0.15)
    pyautogui.mouseDown()
    time.sleep(0.05)
    pyautogui.mouseUp()


def drag(start, end, duration=0.5):
    pyautogui.moveTo(*to_screen(start), duration=0.15)
    pyautogui.mouseDown()
    time.sleep(0.1)
    pyautogui.moveTo(*to_screen(end), duration=duration)
    time.sleep(0.1)
    pyautogui.mouseUp()


def park_mouse():
    pyautogui.moveTo(*to_screen(PARK_MOUSE))


def colour_is(img, pos, bgr, tolerance=30):
    x, y = pos
    patch = img[y - 2:y + 3, x - 2:x + 3].reshape(-1, 3).mean(axis=0)
    return bool(np.all(np.abs(patch - bgr) <= tolerance))


def get_state(img):
    """Which screen are we on? Each button has its own colour."""
    if colour_is(img, (1132, 513), (6, 164, 48)):
        return "preview"                       # wave preview, Fight button showing
    if colour_is(img, (793, 534), (10, 124, 218)):
        return "victory"
    if colour_is(img, (793, 621), (178, 223, 65)):
        return "skill_points"
    if colour_is(img, (652, 418), (17, 169, 24)):
        return "confirm"                       # tick / cross on the map
    if colour_is(img, MAP_ATTACK, (70, 182, 120)):
        return "map"
    if colour_is(img, (32, 225), (11, 135, 226)):
        return "our_turn"
    return "waiting"


def best_match(area, tpl):
    result = cv.matchTemplate(area, tpl, cv.TM_CCOEFF_NORMED)
    _, score, _, pos = cv.minMaxLoc(result)
    return score, pos


# ── wave previews ────────────────────────────────────────────────────
def arrow_showing(img, pos):
    return colour_is(img, pos, (42, 100, 220), tolerance=40)


def boss_pixels(img):
    """The boss is the only purple raptor."""
    hsv = cv.cvtColor(img[100:560, 380:1150], cv.COLOR_BGR2HSV)
    h, s, v = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
    return int(((h >= 140) & (h <= 170) & (s > 90) & (v > 60)).sum())


def settled_preview():
    """Screenshot once the wave preview has finished changing (an arrow shows)."""
    end = time.time() + 3
    img = grab()
    while time.time() < end and not (arrow_showing(img, WAVE_PREV) or arrow_showing(img, WAVE_NEXT)):
        time.sleep(0.3)
        img = grab()
    return img


def boss_in_raid():
    """Flip through every wave preview. True as soon as one shows the boss."""
    img = settled_preview()
    for arrow in (WAVE_NEXT, WAVE_PREV):
        for _ in range(8):
            if boss_pixels(img) >= BOSS_PIXELS:
                return True
            if not arrow_showing(img, arrow):
                break
            click(arrow)
            park_mouse()
            time.sleep(WAVE_DELAY)
            img = settled_preview()
    return boss_pixels(img) >= BOSS_PIXELS


def retreat():
    print("  No boss - retreating")
    click(RETREAT_FLAG)
    time.sleep(0.8)
    if not colour_is(grab(), RETREAT_BUTTON, (126, 141, 146)):
        click(RETREAT_FLAG)              # the flag closes it again if clicked twice
        time.sleep(0.8)
    click(RETREAT_BUTTON)
    park_mouse()
    time.sleep(3)


# ── placing the army ─────────────────────────────────────────────────
def units_placed(img):
    """'0' or '7' from the "N / 10 Units" counter, or None."""
    area = img[558:598, 2:40]     # just the first digit
    scores = {n: best_match(area, template(f"units_{n}"))[0] for n in ("0", "7")}
    best = max(scores, key=scores.get)
    return best if scores[best] > 0.85 else None


def bar(img):
    return img[715:800]


def find_icon(img, name):
    score, (x, y) = best_match(bar(img), template(f"bar_{name}"))
    h, w = template(f"bar_{name}").shape[:2]
    return (x + w // 2, 715 + y + h // 2) if score >= ICON_CONFIDENCE else None


def scroll_bar(forward):
    """Drag the unit bar. Returns False once it can't go any further."""
    before = bar(grab())
    start, end = (1050, UNIT_BAR_Y), (350, UNIT_BAR_Y)
    drag(start, end) if forward else drag(end, start)
    park_mouse()
    time.sleep(1)
    after = bar(grab())
    if np.abs(after.astype(int) - before).mean() > 3:
        return True
    pyautogui.moveTo(*to_screen((640, UNIT_BAR_Y)))      # try the mouse wheel instead
    pyautogui.scroll(-5 if forward else 5)
    park_mouse()
    time.sleep(1)
    return np.abs(bar(grab()).astype(int) - before).mean() > 3


def locate(name):
    """Scroll the unit bar until this unit shows up."""
    for forward, tries in ((True, 12), (False, 25)):
        for _ in range(tries):
            pos = find_icon(grab(), name)
            if pos:
                return pos
            if not scroll_bar(forward):
                break
    return find_icon(grab(), name)


def place_army():
    print("  Placing the army")
    for name, count in ARMY:
        for _ in range(count):
            pos = locate(name)
            if not pos:
                stop(f"Couldn't find the {name} in the unit bar")
            click(pos)
            park_mouse()
            time.sleep(PLACE_DELAY)


def army_ready():
    """Make sure all 7 units are on the field, placing them if it's empty."""
    placed = units_placed(grab())
    if placed == "7":
        return True
    if placed == "0":
        place_army()
        time.sleep(0.5)
        if units_placed(grab()) == "7":
            return True
        stop("Placed the army but the counter doesn't say 7 / 10 (a unit missing or not ready?)")
    return False


# ── battle ───────────────────────────────────────────────────────────
def find_rock(img, rocks):
    best = None
    slack = 5
    for square, (cx, cy) in ROCK_SQUARES.items():
        for name, rock, mask, (dx, dy) in rocks:
            h, w = rock.shape[:2]
            x, y = cx + dx - slack, cy + dy - slack
            area = img[y:y + h + 2 * slack, x:x + w + 2 * slack]
            result = cv.matchTemplate(area, rock, cv.TM_CCOEFF_NORMED, mask=mask)
            score = float(np.nan_to_num(result, nan=0, posinf=0, neginf=0).max())
            if score >= ROCK_CONFIDENCE and (best is None or score > best[2]):
                best = (square, name, score)
    return best


def selected_type(img):
    """Read the unit name panel at the bottom left."""
    area = img[700:752, 15:150]
    scores = {kind: best_match(area, template(f"name_{kind}"))[0]
              for kind in ("frag", "heavy", "demolisher")}
    best = max(scores, key=scores.get)
    return best if scores[best] > 0.8 else None


def attack_unavailable(img, icon):
    x, y = icon
    patch = img[y - 22:y + 23, x - 22:x + 23].astype(int)
    b, g, r = patch[:, :, 0], patch[:, :, 1], patch[:, :, 2]
    return ((r > 70) & (g < 45) & (b < 60)).mean() > 0.3


class Bot:
    def __init__(self, sp):
        self.rocks = load_rocks()
        self.sp = sp
        self.next_crusher = 0
        self.in_boss_fight = False
        self.new_battle()

    def new_battle(self):
        self.turn = 1
        self.passes = 0
        self.ammo = {}
        self.ready = {}
        self.misses = {}
        self.last_used = {}

    def is_ready(self, unit, name):
        return self.misses.get(unit, 0) < 2 and self.ready.get((unit, name), 0) <= self.turn

    def shots_left(self, unit, name):
        return self.ammo.get((unit, name), ATTACKS[name][1])

    def record_shot(self, unit, name):
        _, full, reload_turns, cooldown = ATTACKS[name]
        wait = cooldown
        if full:
            left = self.shots_left(unit, name) - 1
            if left <= 0:
                left, wait = full, max(cooldown, reload_turns)
            self.ammo[unit, name] = left
        self.ready[unit, name] = self.turn + 1 + wait
        self.last_used[unit] = self.turn

    def attack(self, unit, name, target):
        pos, kind = UNITS[unit]
        icon = ATTACKS[name][0]
        print(f"  Turn {self.turn}: {unit} - {name}")
        click(pos)
        time.sleep(CLICK_DELAY)
        if name not in DEFAULT_ATTACKS:
            click(icon)
            time.sleep(CLICK_DELAY)

        img = grab()
        if get_state(img) != "our_turn":
            return False
        if selected_type(img) != kind:
            print("    couldn't select it (dead?)")
            self.misses[unit] = self.misses.get(unit, 0) + 1
            for other in ATTACKS:
                self.ready[unit, other] = max(self.ready.get((unit, other), 0), self.turn + 1)
            return False
        self.misses[unit] = 0
        if attack_unavailable(img, icon):
            print("    still reloading or cooling down")
            self.ready[unit, name] = self.turn + 1
            return False

        click(target)
        park_mouse()
        end = time.time() + ATTACK_WAIT
        while time.time() < end:
            if get_state(grab()) != "our_turn":
                self.record_shot(unit, name)
                return True
            time.sleep(0.1)
        print("    didn't fire")
        self.ready[unit, name] = self.turn + 1
        return False

    def take_turn(self):
        park_mouse()
        time.sleep(SETTLE_DELAY)
        img = grab()
        if get_state(img) != "our_turn":
            return

        plan = []
        rock = find_rock(img, self.rocks)
        if rock:
            print(f"  Rock on {rock[0]} ({rock[1]}, {rock[2]:.2f})")
            order = CRUSHERS[self.next_crusher:] + CRUSHERS[:self.next_crusher]
            plan += [(unit, "Earthquake", MIDDLE_MIDDLE) for unit in order]
        heavies = sorted(HEAVIES, key=lambda unit: self.last_used.get(unit, 0))
        plan += [(FRAG, "Scattershot", FRONT_MIDDLE)]
        plan += [(unit, "Mow Down", FRONT_MIDDLE) for unit in heavies]

        for unit, name, target in plan:
            if self.is_ready(unit, name) and self.attack(unit, name, target):
                if name == "Earthquake":
                    self.next_crusher = 1 - CRUSHERS.index(unit)
                self.passes = 0
                self.turn += 1
                return
            if get_state(grab()) != "our_turn":
                return

        self.passes += 1
        if self.passes > MAX_PASSES:
            stop("No unit has been able to attack for several turns")
        print(f"  Turn {self.turn}: nobody can attack, passing")
        click(PASS_BUTTON)
        park_mouse()
        self.turn += 1
        time.sleep(2)

    def preview(self):
        """On the wave preview: fight if the boss is there, otherwise retreat."""
        if self.sp + SP_PER_BOSS > SP_LIMIT:
            stop(f"{self.sp:,} SP pooled - one more boss would go over the {SP_LIMIT:,} limit")
        time.sleep(1.5)             # let the preview finish loading
        if not boss_in_raid():
            retreat()
            return
        print("  Boss found!")
        if not army_ready():
            retreat()               # army half placed or unreadable: start the raid over
            return
        self.new_battle()
        self.in_boss_fight = True
        click(FIGHT_BUTTON)
        park_mouse()
        time.sleep(2)

    def victory(self):
        if self.in_boss_fight:
            self.sp += SP_PER_BOSS
            save_sp(self.sp)
            print(f"Boss beaten! {self.sp:,} / {SP_LIMIT:,} SP")
        self.in_boss_fight = False
        click(VICTORY_OKAY)
        time.sleep(1.5)
        if self.sp >= SP_LIMIT:
            stop(f"Reached {self.sp:,} SP")

    def run(self):
        print(f"{self.sp:,} / {SP_LIMIT:,} SP so far. Starting in 5 seconds - switch to the game")
        time.sleep(5)
        raids = 0
        last_action = time.time()

        while True:
            state = get_state(grab())
            if state == "preview":
                raids += 1
                print(f"Raid {raids}")
                self.preview()
            elif state == "map":
                click(MAP_ATTACK)
                park_mouse()
                time.sleep(1.5)
            elif state == "confirm":
                click(CONFIRM_YES)
                park_mouse()
                time.sleep(3)
            elif state == "our_turn":
                self.take_turn()
            elif state == "victory":
                self.victory()
            elif state == "skill_points":
                click(SKILL_OKAY)
                time.sleep(1.5)
            else:
                if time.time() - last_action > STUCK_TIMEOUT:
                    stop(f"Nothing recognised for {STUCK_TIMEOUT} seconds")
                time.sleep(SCAN_INTERVAL)
                continue
            last_action = time.time()


def read_sp():
    try:
        with open(SP_FILE) as f:
            return int(f.read().strip() or 0)
    except (OSError, ValueError):
        return 0


def save_sp(sp):
    with open(SP_FILE, "w") as f:
        f.write(str(sp))


def stop(reason):
    path = os.path.join(HERE, "stuck.png")
    cv.imwrite(path, grab())
    sys.exit(f"{reason}. Stopped - screenshot saved to {path}")


def check():
    print("Taking a screenshot in 5 seconds - switch to the game")
    time.sleep(5)
    img = grab()
    print("Screen:", get_state(img))
    print("Purple boss pixels:", boss_pixels(img), "(boss if", BOSS_PIXELS, "or more)")
    print("Wave arrows - back:", arrow_showing(img, WAVE_PREV), " next:", arrow_showing(img, WAVE_NEXT))
    print("Units placed:", units_placed(img))
    print("In unit bar:", {name: find_icon(img, name) for name, _ in ARMY})
    print("Selected unit:", selected_type(img))
    print("Rock:", find_rock(img, load_rocks()))
    points = [(name, pos) for name, (pos, _) in UNITS.items()]
    points += [("front middle", FRONT_MIDDLE), ("middle middle", MIDDLE_MIDDLE),
               ("wave back", WAVE_PREV), ("wave next", WAVE_NEXT), ("flag", RETREAT_FLAG),
               ("Retreat!", RETREAT_BUTTON), ("Fight", FIGHT_BUTTON), ("map Attack", MAP_ATTACK),
               ("tick", CONFIRM_YES), ("victory Okay", VICTORY_OKAY), ("Pass", PASS_BUTTON)]
    for name, pos in points:
        cv.circle(img, pos, 5, (255, 0, 255), -1)
        cv.putText(img, name, (pos[0] + 8, pos[1] + 4), cv.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 0), 3)
        cv.putText(img, name, (pos[0] + 8, pos[1] + 4), cv.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1)
    path = os.path.join(HERE, "check.png")
    cv.imwrite(path, img)
    print("Saved", path)


if __name__ == "__main__":
    try:
        if "--check" in sys.argv:
            check()
        else:
            sp = read_sp()
            if "--sp" in sys.argv:
                sp = int(sys.argv[sys.argv.index("--sp") + 1].replace(",", ""))
                save_sp(sp)
            Bot(sp).run()
    except (KeyboardInterrupt, pyautogui.FailSafeException):
        print("\nStopped")
