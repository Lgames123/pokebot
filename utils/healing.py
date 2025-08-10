import os
import time
import threading
import keyboard
import pyautogui
import cv2
import numpy as np
from PIL import ImageGrab

healing_running = True

ASSETS_PATH = os.path.join("assets")
ANCHOR_IMAGE = os.path.join(ASSETS_PATH, "pokemon_anchor.png")

# Custom crop boundaries
crop_y1, crop_y2 = 7, 16
crop_x1, crop_x2 = 28, 31

def locate_hp_bar_near_anchor(anchor_path, debug=False):
    try:
        anchor = pyautogui.locateOnScreen(anchor_path, confidence=0.8)
        if anchor is None:
            print("[Healing] Anchor not found.")
            return True, None  # assume HP is fine

        region_x = int(max(0, anchor.left + 90))  # Modified from +128 to +90
        region_y = int(max(0, anchor.top + 60))
        region_w = 80
        region_h = 25

        screen = ImageGrab.grab(bbox=(region_x, region_y, region_x + region_w, region_y + region_h))
        screen_cv = cv2.cvtColor(np.array(screen), cv2.COLOR_RGB2BGR)

        # Apply cropping
        cropped = screen_cv[crop_y1:crop_y2, crop_x1:crop_x2]

        # Convert to HSV and create green mask
        hsv = cv2.cvtColor(cropped, cv2.COLOR_BGR2HSV)
        lower_green = np.array([36, 50, 50])
        upper_green = np.array([89, 255, 255])
        green_mask = cv2.inRange(hsv, lower_green, upper_green)

        green_pixels = cv2.countNonZero(green_mask)
        total_pixels = cropped.shape[0] * cropped.shape[1]
        green_ratio = green_pixels / total_pixels

        if debug:
            cropped_debug_path = os.path.join(ASSETS_PATH, "debug_cropped_healing_region.png")
            green_mask_debug_path = os.path.join(ASSETS_PATH, "debug_green_mask.png")
            cv2.imwrite(cropped_debug_path, cropped)
            cv2.imwrite(green_mask_debug_path, green_mask)
            print(f"[Debug] Saved cropped healing region to {cropped_debug_path}")
            print(f"[Debug] Saved green mask to {green_mask_debug_path}")
            print(f"[Debug] Green ratio: {green_ratio:.2f}")

        return green_ratio > 0.2, screen_cv  # Update threshold if needed
    except Exception as e:
        print(f"Error: {e}")
        return True, None

def monitor_escape_key():
    global healing_running
    keyboard.wait("esc")
    print("[ESC] pressed. Stopping healing.")
    healing_running = False

def healing_loop():
    global healing_running
    print("[Healing] Loop started. Press ESC to stop healing.")
    threading.Thread(target=monitor_escape_key, daemon=True).start()

    while healing_running:
        is_hp_full, screen_cv = locate_hp_bar_near_anchor(ANCHOR_IMAGE, debug=False)

        if not is_hp_full:
            print("[Healing] HP is low. Pressing '4'.")
            if screen_cv is not None:
                debug_path = os.path.join(ASSETS_PATH, "debug_healing_region.png")
                cv2.imwrite(debug_path, screen_cv)
            keyboard.press('4')
            time.sleep(0.05)
            keyboard.release('4')

        time.sleep(0.5)
