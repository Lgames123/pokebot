# core/battle.py
import time
import cv2
import numpy as np
import pyautogui
import keyboard
import os
from core.minimap import locate_battlelist_anchor, grab_screen

# Paths
CREATURE_ICON_PATHS = ["assets/icon_male.png", "assets/icon_female.png"]
TARGETED_ICONS_FOLDER = "assets/TargetCreature"

def find_creatures_in_battle():
    anchor = locate_battlelist_anchor()
    if anchor is None:
        print("Battle list anchor not found.")
        return [], None

    x, y = anchor
    width, height = 180, 200
    region = (x, y, x + width, y + height)
    screenshot = grab_screen(region)
    screenshot_gray = cv2.cvtColor(screenshot, cv2.COLOR_BGR2GRAY)

    matches = []
    for path in CREATURE_ICON_PATHS:
        icon = cv2.imread(path)
        if icon is None:
            print(f"Error loading icon: {path}")
            continue

        icon_gray = cv2.cvtColor(icon, cv2.COLOR_BGR2GRAY)
        res = cv2.matchTemplate(screenshot_gray, icon_gray, cv2.TM_CCOEFF_NORMED)
        threshold = 0.85
        loc = np.where(res >= threshold)
        matches += list(zip(*loc[::-1]))

    # Group by row and eliminate the topmost row
    matches_sorted = sorted(matches, key=lambda p: p[1])
    rows = {}
    for pt in matches_sorted:
        row_y = pt[1] // 40  # each row ~40px height
        if row_y not in rows:
            rows[row_y] = (x + pt[0], y + pt[1])

    if not rows:
        return [], region

    min_row = min(rows.keys())  # player's creature row
    filtered = [coord for row, coord in rows.items() if row != min_row]

    return filtered, region


def is_targeting_active(region):
    threshold = 0.25  # lower is better for TM_SQDIFF_NORMED

    for filename in os.listdir(TARGETED_ICONS_FOLDER):
        path = os.path.join(TARGETED_ICONS_FOLDER, filename)
        if not os.path.isfile(path):
            continue

        icon = cv2.imread(path, cv2.IMREAD_UNCHANGED)
        if icon is None:
            print(f"Warning: could not load {path}")
            continue

        if icon.shape[2] == 4:
            mask = icon[:, :, 3]
            icon_bgr = icon[:, :, :3]
        else:
            icon_bgr = icon
            mask = None

        try:
            res = cv2.matchTemplate(region, icon_bgr, cv2.TM_SQDIFF_NORMED, mask=mask)
        except cv2.error as e:
            print(f"Error matching {filename}: {e}")
            continue

        min_val, _, _, _ = cv2.minMaxLoc(res)
        print(f"Matching {filename}: {min_val:.4f}")
        if min_val <= threshold:
            return True

    return False

def click_and_attack_loop():
    fail_count = 0  # Per-target failsafe
    global_fail_counter = 0  # Overall loop failsafe
    max_global_fails = 5

    while True:
        creatures, battle_region = find_creatures_in_battle()
        if not creatures:
            print("No more creatures found. Waiting 3 seconds before final check...")
            time.sleep(3)
            creatures, battle_region = find_creatures_in_battle()
            if not creatures:
                print("Final check confirms no creatures. Stopping.")
                break
            else:
                print("Creatures found in final check. Resuming...")

        if global_fail_counter >= max_global_fails:
            print(f"Global failsafe triggered: {max_global_fails} repeated cycles. Stopping attack loop to prevent character death.")
            break

        for (cx, cy) in creatures:
            pyautogui.click(cx + 10, cy + 10)
            time.sleep(0.3)

            start_time = time.time()
            while True:
                screen = grab_screen(battle_region)
                region_y = cy - battle_region[1]
                region_x = cx - battle_region[0]

                icon_size = 22
                half_size = icon_size // 2
                center_x = region_x - 40
                center_y = region_y + 10

                region_top = max(0, center_y - half_size)
                region_bottom = region_top + icon_size
                region_left = max(0, center_x - half_size)
                region_right = region_left + icon_size

                creature_region = screen[region_top:region_bottom, region_left:region_right]

                if not is_targeting_active(creature_region):
                    print("Creature defeated. Moving to next.")
                    fail_count = 0  # Reset target fail count
                    break

                if time.time() - start_time > 10:
                    print("Target unchanged for 5s. Skipping target.")
                    fail_count += 1
                    keyboard.press_and_release('tab')
                    if fail_count >= 3:
                        print("Failsafe triggered: 3 timeouts reached. Ending loop.")
                        return
                    break

                for key in ["f1", "f2", "f3", "f4"]:
                    keyboard.press(key)
                    time.sleep(0.05)
                    keyboard.release(key)

                time.sleep(0.5)

        global_fail_counter += 1
        print(f"Rechecking for remaining creatures... (loop {global_fail_counter})")


def attack_visible_creatures():
    print("Starting attack loop...")
    click_and_attack_loop()