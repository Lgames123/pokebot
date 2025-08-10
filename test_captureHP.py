import os
import cv2
import numpy as np
from PIL import ImageGrab
import pyautogui
from utils.healing import ANCHOR_IMAGE, ASSETS_PATH

# Custom crop configuration (adjust as needed)
crop_y1, crop_y2 = 7, 16
crop_x1, crop_x2 = 28, 31

def capture_and_crop_hp_bar(anchor_path):
    try:
        anchor = pyautogui.locateOnScreen(anchor_path, confidence=0.8)
        if anchor is None:
            print("[Test] Anchor not found.")
            return None, None

        region_x = int(max(0, anchor.left + 90))
        region_y = int(max(0, anchor.top + 60))
        region_w = 80
        region_h = 25

        # Capture screen
        screen = ImageGrab.grab(bbox=(region_x, region_y, region_x + region_w, region_y + region_h))
        screen_cv = cv2.cvtColor(np.array(screen), cv2.COLOR_RGB2BGR)

        # Apply custom crop
        cropped = screen_cv[crop_y1:crop_y2, crop_x1:crop_x2]

        return screen_cv, cropped
    except Exception as e:
        print(f"[Test] Error: {e}")
        return None, None

if __name__ == "__main__":
    print("[Test] Capturing and cropping HP bar region...")

    screen, cropped = capture_and_crop_hp_bar(ANCHOR_IMAGE)

    if screen is not None and cropped is not None:
        raw_path = os.path.join(ASSETS_PATH, "test_raw_hp_region.png")
        cropped_path = os.path.join(ASSETS_PATH, "test_cropped_hp_region.png")

        cv2.imwrite(raw_path, screen)
        cv2.imwrite(cropped_path, cropped)

        print(f"[Test] Saved raw region: {raw_path}")
        print(f"[Test] Saved cropped region: {cropped_path}")
    else:
        print("[Test] Could not capture region.")
