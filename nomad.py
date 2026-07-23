import time
import pyautogui
# ─── CONFIG ──────────────────────────────────────────────────────────

loading_screen = 'loading3.png'

fight          = 'fight2.png'
wasp = 'wasp.png'
okay_button = 'okay_button2.png'
orange_okay = 'orange_okay2.png'
loading = 'loading4.png'
CONFIDENCE     = 0.6
DELAY_BEFORE   = 6
SCAN_INTERVAL  = 0.5
APPEAR_TIMEOUT = 10    # seconds to wait for each image to appear
# ─────────────────────────────────────────────────────────────────────

def get_scaling():
    screen_w, screen_h = pyautogui.size()
    shot = pyautogui.screenshot()
    shot_w, shot_h = shot.size
    return shot_w / screen_w, shot_h / screen_h

def wait_until_gone(image, confidence=CONFIDENCE, interval=SCAN_INTERVAL):
    """Block until `image` no longer appears on screen."""
    while True:
        try:
            found = pyautogui.locateOnScreen(image, confidence=confidence)
        except pyautogui.ImageNotFoundException:
            # If it never sees the image at all, that's "gone" too
            break

        # If locateOnScreen used to find it but now returns None → also gone
        if found is None:
            break

        # Otherwise it’s still visible, wait a bit and try again
        time.sleep(interval)
def click_image(img, clicks=1, confidence=CONFIDENCE, scale=(1,1), **move_kwargs):
    """Find center of `img`, scale coordinates, move & click."""
    pos = pyautogui.locateCenterOnScreen(img, confidence=confidence)
    if not pos:
        raise RuntimeError(f"Could not find {img} on screen")
    x = pos.x / scale[0]
    y = pos.y / scale[1]
    #pyautogui.moveTo(x, y, **move_kwargs)
    print(x, y)
    for _ in range(clicks):
        pyautogui.click(x,y)

def main():
    while True:
        time.sleep(DELAY_BEFORE)
        scale = get_scaling()

        # 1) Attack
        click_image(fight, clicks=1, scale=scale, duration=0.2)

        # 2) Check
        wait_until_gone(loading_screen)

        pyautogui.moveTo(689, 605, duration=0.2)
        pyautogui.mouseDown(689, 605)
        pyautogui.mouseUp(689, 605)

        pyautogui.moveTo(561, 998, duration=0.2)
        pyautogui.mouseDown(561, 998)
        pyautogui.mouseUp(561, 998)
        time.sleep(2)

        wasp_pos = pyautogui.locateCenterOnScreen(wasp, confidence=CONFIDENCE)
        wasp_screen_x = wasp_pos.x / scale[0]
        wasp_screen_y = wasp_pos.y / scale[1]
        pyautogui.mouseDown(wasp_screen_x, wasp_screen_y)
        pyautogui.mouseUp(wasp_screen_x, wasp_screen_y)

        time.sleep(10)

        pyautogui.moveTo(883, 532, duration=0.2)
        pyautogui.mouseDown(883, 532)
        pyautogui.mouseUp(883, 532)

        pyautogui.moveTo(908, 331, duration=0.2)
        pyautogui.mouseDown(908, 331)
        pyautogui.mouseUp(908, 331)

        time.sleep(14)

        pyautogui.moveTo(702, 409, duration=0.2)
        pyautogui.mouseDown(702, 409)
        pyautogui.mouseUp(702, 409)


        pyautogui.moveTo(908, 331, duration=0.2)
        pyautogui.mouseDown(908, 331)
        pyautogui.mouseUp(908, 331)

        time.sleep(14)


        pyautogui.moveTo(1018, 581, duration=0.2)
        pyautogui.mouseDown(1018, 581)
        pyautogui.mouseUp(1018, 581)


        pyautogui.moveTo(908, 331, duration=0.2)
        pyautogui.mouseDown(908, 331)
        pyautogui.mouseUp(908, 331)

        time.sleep(14)


        pyautogui.moveTo(1198, 663, duration=0.2)
        pyautogui.mouseDown(1198, 663)
        pyautogui.mouseUp(1198, 663)


        pyautogui.moveTo(908, 331, duration=0.2)
        pyautogui.mouseDown(908, 331)
        pyautogui.mouseUp(908, 331)

        time.sleep(10)

        click_image(orange_okay, clicks=1, scale=scale, duration=0.2)
        click_image(okay_button, clicks=1, scale=scale, duration=0.2)
        wait_until_gone(loading)
        time.sleep(0.1)


if __name__ == '__main__':
    main()