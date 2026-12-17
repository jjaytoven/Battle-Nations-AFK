#!/usr/bin/env python3
# pip install pyautogui opencv-python numpy pillow
"""
Battle Nations - Boar Badlands farming (3-wave battles)

Start it on the "Fight" screen with your troops already placed, the game full
screen, and the green repeat switch on the Victory window turned ON.

    python boar_waves_optimal.py            run the bot
    python boar_waves_optimal.py --check    click nothing, save check.png showing
                                            every click position and what the bot sees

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

FIGHT_BUTTON  = (1193, 513)
VICTORY_OKAY  = (835, 531)
SKILL_OKAY    = (795, 637)
PASS_BUTTON   = (74, 216)
PARK_MOUSE    = (640, 720)     # empty ground, keeps the mouse off the units

FRONT_MIDDLE  = (718, 328)     # enemy front row, middle square
MIDDLE_MIDDLE = (822, 277)     # enemy middle row, middle square

# Attack icons at the bottom of the screen
FRAG_ATTACK_2 = (381, 748)     # the frag's two attacks share one box, so it's closer in
ATTACK_1, ATTACK_2, ATTACK_3 = (317, 748), (430, 748), (542, 748)

# Where to click each unit
UNITS = {
    "Ranged frag":         (561, 389),
    "Heavy 1 (far right)": (783, 489),
    "Heavy 2":             (679, 434),
    "Heavy 3":             (472, 331),
    "Heavy 4 (far left)":  (368, 279),
    "Crusher 1 (front)":   (459, 534),
    "Crusher 2 (back)":    (338, 487),
}
FRAG = "Ranged frag"
HEAVIES = [name for name in UNITS if name.startswith("Heavy")]
CRUSHERS = [name for name in UNITS if name.startswith("Crusher")]

# Ammo, reload and cooldown (in turns) from battlenations.miraheze.org
# ammo None = unlimited
ATTACKS = {
    #                   icon           ammo  reload  cooldown
    "Scattershot":   (FRAG_ATTACK_2, 3,    2,      2),   # hits the first two rows, all columns
    "Mow Down":      (ATTACK_1,      2,    5,      2),   # hits the first two rows, all columns
    "Get In Line":   (ATTACK_2,      3,    5,      2),   # hits one column hard
    "10 Ton Drop":   (ATTACK_2,      None, 0,      4),   # hits one square hard
    "Earthquake":    (ATTACK_3,      None, 0,      6),   # only hurts rocks
}

# These start with the crosshair on the middle square of the middle row. It has
# to be dragged onto the target, then the target clicked.
DRAG_ATTACKS = ("Get In Line", "10 Ton Drop")

# Centre of each square in the enemy front row, left to right
FRONT_ROW = [(511, 225), (615, 277), (718, 328), (822, 380), (926, 432)]

# From a front row square to the one behind it
NEXT_ROW = (104, -52)

# Rock picture -> where its top-left corner sits relative to the square's centre
ROCKS = {
    "rock_small.png": (-28, -38),
    "rock_tall.png":  (-62, -69),
    "rock_big.png":   (-54, -89),
}
ROCK_CONFIDENCE = 0.6

SCAN_INTERVAL = 0.3
CLICK_DELAY   = 0.4    # pause between unit -> attack -> target clicks
DRAG_TIME     = 0.6    # how long dragging the crosshair takes
SETTLE_DELAY  = 0.5    # pause once it becomes our turn, before looking for rocks
ATTACK_WAIT   = 3      # seconds for an attack to start before trying the next unit
STUCK_TIMEOUT = 90     # stop if nothing recognisable happens for this long
MAX_PASSES    = 5      # stop after passing this many turns in a row
# ─────────────────────────────────────────────────────────────────────

HERE = os.path.dirname(os.path.abspath(__file__))


def load_rocks():
    rocks = []
    for name, offset in ROCKS.items():
        img = cv.imread(os.path.join(HERE, name), cv.IMREAD_UNCHANGED)
        if img is None:
            sys.exit(f"Missing {name} - keep it in the same folder as this script")
        # the transparent part of the PNG is ignored when matching
        mask = cv.merge([img[:, :, 3]] * 3)
        rocks.append((name, img[:, :, :3], mask, offset))
    return rocks


def grab():
    """Screenshot as a 1280x800 OpenCV image."""
    shot = cv.cvtColor(np.array(pyautogui.screenshot().convert("RGB")), cv.COLOR_RGB2BGR)
    return cv.resize(shot, (REF_W, REF_H), interpolation=cv.INTER_AREA)


def click(pos):
    screen_w, screen_h = pyautogui.size()
    x, y = pos[0] * screen_w / REF_W, pos[1] * screen_h / REF_H
    pyautogui.moveTo(x, y, duration=0.15)
    pyautogui.mouseDown()
    time.sleep(0.05)
    pyautogui.mouseUp()


def drag(start, end):
    """Press and hold on start, move to end, let go."""
    screen_w, screen_h = pyautogui.size()
    pyautogui.moveTo(start[0] * screen_w / REF_W, start[1] * screen_h / REF_H, duration=0.15)
    pyautogui.mouseDown()
    time.sleep(0.15)
    pyautogui.moveTo(end[0] * screen_w / REF_W, end[1] * screen_h / REF_H, duration=DRAG_TIME)
    time.sleep(0.15)
    pyautogui.mouseUp()


def park_mouse():
    screen_w, screen_h = pyautogui.size()
    pyautogui.moveTo(PARK_MOUSE[0] * screen_w / REF_W, PARK_MOUSE[1] * screen_h / REF_H)


def colour_is(img, pos, bgr, tolerance=30):
    x, y = pos
    patch = img[y - 2:y + 3, x - 2:x + 3].reshape(-1, 3).mean(axis=0)
    return bool(np.all(np.abs(patch - bgr) <= tolerance))


def get_state(img):
    """Which screen are we on? Each button has its own colour."""
    if colour_is(img, (1132, 513), (6, 164, 48)):
        return "fight"
    if colour_is(img, (793, 534), (10, 124, 218)):
        return "victory"
    if colour_is(img, (793, 621), (178, 223, 65)):
        return "skill_points"
    if colour_is(img, (32, 225), (11, 135, 226)):    # Pass is faded when it's not our turn
        return "our_turn"
    return "waiting"


def find_rock(img, rocks):
    """Look for a rock on each front row square. Returns (square, name, score) or None."""
    best = None
    slack = 5
    for square, (cx, cy) in enumerate(FRONT_ROW, start=1):
        for name, rock, mask, (dx, dy) in rocks:
            h, w = rock.shape[:2]
            x, y = cx + dx - slack, cy + dy - slack
            area = img[y:y + h + 2 * slack, x:x + w + 2 * slack]
            result = cv.matchTemplate(area, rock, cv.TM_CCOEFF_NORMED, mask=mask)
            score = float(np.nan_to_num(result, nan=0, posinf=0, neginf=0).max())
            if score >= ROCK_CONFIDENCE and (best is None or score > best[2]):
                best = (square, name, score)
    return best


def boar_at(img, pos):
    """Boars are pink, purple or blue. The sand, rocks and highlights aren't."""
    x, y = pos
    hsv = cv.cvtColor(img[y - 48:y + 14, x - 30:x + 31], cv.COLOR_BGR2HSV)
    h, s, v = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
    return (((h >= 115) | (h <= 6)) & (s > 70) & (v > 50)).mean() > 0.28


def find_boars(img):
    """For each column: the squares (front row, then second row) that hold a boar."""
    columns = []
    for x, y in FRONT_ROW:
        squares = [(x, y), (x + NEXT_ROW[0], y + NEXT_ROW[1])]
        columns.append([square for square in squares if boar_at(img, square)])
    return columns


def attack_unavailable(img, icon):
    """Attacks that are reloading or cooling down turn dark red."""
    x, y = icon
    patch = img[y - 22:y + 23, x - 22:x + 23].astype(int)
    b, g, r = patch[:, :, 0], patch[:, :, 1], patch[:, :, 2]
    return ((r > 70) & (g < 45) & (b < 60)).mean() > 0.3


def unit_selected(img, pos):
    """The selected unit has a bright blue outline."""
    x, y = pos
    patch = img[y - 75:y + 45, x - 70:x + 70].astype(int)
    b, g, r = patch[:, :, 0], patch[:, :, 1], patch[:, :, 2]
    return ((b > 200) & (g > 140) & (g < 200) & (r < 70)).sum() > 400


class Bot:
    def __init__(self):
        self.rocks = load_rocks()
        self.outline_seen = False
        self.next_crusher = 0
        self.new_battle()

    def new_battle(self):
        self.turn = 1
        self.passes = 0
        self.ammo = {}        # (unit, attack) -> shots left
        self.ready = {}       # (unit, attack) -> first turn it can be used again
        self.misses = {}      # unit -> times in a row it couldn't be selected
        self.last_used = {}   # unit -> last turn it attacked

    # ── keeping track of ammo ────────────────────────────────────────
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

    # ── attacking ────────────────────────────────────────────────────
    def attack(self, unit, name, target):
        """Unit -> attack icon -> (drag) -> target. True if the attack actually went off."""
        icon = ATTACKS[name][0]
        print(f"  Turn {self.turn}: {unit} - {name}")
        click(UNITS[unit])
        time.sleep(CLICK_DELAY)
        click(icon)
        time.sleep(CLICK_DELAY)

        # Make sure we really have this unit and attack before spending a shot.
        img = grab()
        if unit_selected(img, UNITS[unit]):
            self.outline_seen = True
            self.misses[unit] = 0
        elif self.outline_seen:
            if get_state(img) != "our_turn":
                return False
            print("    couldn't select it (dead?)")
            # One retry on a later turn, then leave it out for the rest of the battle.
            self.misses[unit] = self.misses.get(unit, 0) + 1
            for other in ATTACKS:
                self.ready[unit, other] = max(self.ready.get((unit, other), 0), self.turn + 1)
            return False
        if attack_unavailable(img, icon):
            print("    still reloading or cooling down")
            self.ready[unit, name] = self.turn + 1
            return False

        if name in DRAG_ATTACKS and target != MIDDLE_MIDDLE:
            drag(MIDDLE_MIDDLE, target)
            time.sleep(CLICK_DELAY)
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

    def options(self, columns):
        """Every attack worth trying this turn, best first, as (unit, attack, target)."""
        # Rested heavies first, so they take turns and reload at different times.
        heavies = sorted(HEAVIES, key=lambda unit: self.last_used.get(unit, 0))
        line = []
        if any(columns):
            # Aim at the fullest column. Ties go to the one nearest the middle.
            best = max(range(len(columns)), key=lambda c: (len(columns[c]), -abs(c - 2)))
            target = columns[best][0]
            by_ammo = sorted(heavies, key=lambda unit: -self.shots_left(unit, "Get In Line"))
            line = [(unit, "Get In Line", target) for unit in by_ammo]

        wide = [(FRAG, "Scattershot", FRONT_MIDDLE)]
        wide += [(unit, "Mow Down", FRONT_MIDDLE) for unit in heavies]

        # Only one column left: don't waste an attack that could hit ten boars.
        if sum(bool(column) for column in columns) == 1:
            plan = line + wide
        else:
            plan = wide + line
        if line:
            plan += [(unit, "10 Ton Drop", target) for unit in CRUSHERS]
        return plan

    def take_turn(self):
        park_mouse()
        time.sleep(SETTLE_DELAY)
        img = grab()
        if get_state(img) != "our_turn":
            return

        plan = []
        rock = find_rock(img, self.rocks)
        if rock:
            # Alternate between the two crushers.
            print(f"  Rock on front row square {rock[0]} ({rock[1]}, {rock[2]:.2f})")
            order = CRUSHERS[self.next_crusher:] + CRUSHERS[:self.next_crusher]
            plan += [(unit, "Earthquake", MIDDLE_MIDDLE) for unit in order]
        plan += self.options(find_boars(img))

        for unit, name, target in plan:
            if self.is_ready(unit, name) and self.attack(unit, name, target):
                if name == "Earthquake":
                    self.next_crusher = 1 - CRUSHERS.index(unit)
                self.passes = 0
                self.turn += 1
                return
            if get_state(grab()) != "our_turn":
                return      # the turn moved on by itself, look again

        # Nobody could attack: pass so reloads and cooldowns tick down.
        self.passes += 1
        if self.passes > MAX_PASSES:
            stop("No unit has been able to attack for several turns")
        print(f"  Turn {self.turn}: nobody can attack, passing")
        click(PASS_BUTTON)
        park_mouse()
        self.turn += 1
        time.sleep(2)

    def run(self):
        print("Starting in 5 seconds - switch to the game")
        time.sleep(5)
        battles = 0
        last_action = time.time()

        while True:
            state = get_state(grab())

            if state == "fight":
                print(f"Battle {battles + 1}")
                self.new_battle()
                click(FIGHT_BUTTON)
                park_mouse()
                time.sleep(2)
            elif state == "our_turn":
                self.take_turn()
            elif state == "victory":
                battles += 1
                print(f"Victory! Battles won: {battles}")
                click(VICTORY_OKAY)
                time.sleep(1.5)
            elif state == "skill_points":
                click(SKILL_OKAY)
                time.sleep(1.5)
            else:
                if time.time() - last_action > STUCK_TIMEOUT:
                    stop(f"Nothing recognised for {STUCK_TIMEOUT} seconds")
                time.sleep(SCAN_INTERVAL)
                continue

            last_action = time.time()


def stop(reason):
    path = os.path.join(HERE, "stuck.png")
    cv.imwrite(path, grab())
    sys.exit(f"{reason}. Stopped - screenshot saved to {path}")


def check():
    print("Taking a screenshot in 5 seconds - switch to the game")
    time.sleep(5)
    img = grab()
    print("Screen:", get_state(img))
    print("Front row rock:", find_rock(img, load_rocks()))
    print("Boars in each column:", [len(column) for column in find_boars(img)])
    print("Selected unit:", [name for name, pos in UNITS.items() if unit_selected(img, pos)])
    points = list(UNITS.items())
    points += [("front middle", FRONT_MIDDLE), ("middle middle", MIDDLE_MIDDLE),
               ("attack 1", ATTACK_1), ("frag 2", FRAG_ATTACK_2), ("attack 2", ATTACK_2), ("attack 3", ATTACK_3), ("Fight", FIGHT_BUTTON),
               ("victory Okay", VICTORY_OKAY), ("skill Okay", SKILL_OKAY), ("Pass", PASS_BUTTON)]
    for name, pos in points:
        cv.circle(img, pos, 5, (255, 0, 255), -1)
        cv.putText(img, name, (pos[0] + 8, pos[1] + 4), cv.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 0), 3)
        cv.putText(img, name, (pos[0] + 8, pos[1] + 4), cv.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1)
    path = os.path.join(HERE, "check.png")
    cv.imwrite(path, img)
    print("Saved", path)


if __name__ == "__main__":
    try:
        check() if "--check" in sys.argv else Bot().run()
    except (KeyboardInterrupt, pyautogui.FailSafeException):
        print("\nStopped")
