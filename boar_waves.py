#!/usr/bin/env python3
# pip install pyautogui opencv-python numpy pillow
"""
Battle Nations - Boar Badlands farming (3-wave battles)

Start it on the "Fight" screen with your troops already placed, the game full
screen, and the green repeat switch on the Victory window turned ON.

    python boar_waves.py            run the bot
    python boar_waves.py --check    click nothing, save check.png showing every
                                    click position and what the bot sees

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
ATTACK_2 = (381, 748)          # frag: second attack (the spread shot)
ATTACK_3 = (542, 748)          # crusher: third attack (the rock smash)

# (name, where to click the unit, attack icon or None for the default attack)
ATTACKERS = [
    ("Ranged frag",          (561, 389), ATTACK_2),
    ("Heavy 1 (far right)",  (783, 489), None),
    ("Heavy 2",              (679, 434), None),
    ("Heavy 3",              (472, 331), None),
    ("Heavy 4 (far left)",   (368, 279), None),
]

# Used in turn, every time a rock is in the front row
CRUSHERS = [
    ("Crusher 1 (front)", (459, 534), ATTACK_3),
    ("Crusher 2 (back)",  (338, 487), ATTACK_3),
]

# Centre of each square in the enemy front row, left to right
FRONT_ROW = [(511, 225), (615, 277), (718, 328), (822, 380), (926, 432)]

# Rock picture -> where its top-left corner sits relative to the square's centre
ROCKS = {
    "rock_small.png": (-28, -38),
    "rock_tall.png":  (-62, -69),
    "rock_big.png":   (-54, -89),
}
ROCK_CONFIDENCE = 0.6

SCAN_INTERVAL = 0.3
CLICK_DELAY   = 0.4    # pause between unit -> attack -> target clicks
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


def attack(unit, target):
    """Unit -> attack icon -> target. True if the attack actually went off."""
    name, pos, icon = unit
    print(f"  {name}")
    click(pos)
    time.sleep(CLICK_DELAY)
    if icon:
        click(icon)
        time.sleep(CLICK_DELAY)
    click(target)
    park_mouse()

    end = time.time() + ATTACK_WAIT
    while time.time() < end:
        if get_state(grab()) != "our_turn":
            return True
        time.sleep(0.1)
    print("    didn't fire (reloading, cooling down or dead)")
    return False


class Bot:
    def __init__(self):
        self.rocks = load_rocks()
        self.next_attacker = 0
        self.next_crusher = 0
        self.passes = 0

    def take_turn(self):
        park_mouse()
        time.sleep(SETTLE_DELAY)
        img = grab()
        if get_state(img) != "our_turn":
            return

        # Rock in the front row? Use a crusher, alternating between the two.
        rock = find_rock(img, self.rocks)
        if rock:
            print(f"  Rock on front row square {rock[0]} ({rock[1]}, {rock[2]:.2f})")
            for _ in CRUSHERS:
                unit = CRUSHERS[self.next_crusher]
                self.next_crusher = (self.next_crusher + 1) % len(CRUSHERS)
                if attack(unit, MIDDLE_MIDDLE):
                    self.passes = 0
                    return

        # Otherwise frag, then the heavies from right to left, then back to frag.
        for _ in ATTACKERS:
            unit = ATTACKERS[self.next_attacker]
            self.next_attacker = (self.next_attacker + 1) % len(ATTACKERS)
            if attack(unit, FRONT_MIDDLE):
                self.passes = 0
                return

        # Nobody could attack: pass so reloads and cooldowns tick down.
        self.passes += 1
        if self.passes > MAX_PASSES:
            stop("No unit has been able to attack for several turns")
        print("  Nobody can attack, passing")
        click(PASS_BUTTON)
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
                self.next_attacker = 0      # every battle opens with the frag
                self.passes = 0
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
    points = [(n, p) for n, p, _ in ATTACKERS + CRUSHERS]
    points += [("front middle", FRONT_MIDDLE), ("middle middle", MIDDLE_MIDDLE),
               ("attack 2", ATTACK_2), ("attack 3", ATTACK_3), ("Fight", FIGHT_BUTTON),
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
