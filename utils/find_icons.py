import os
import pyautogui
import cv2
import numpy as np

ASSETS_PATH = "assets/waypoints"
ANCHOR_IMAGE_PATH = "assets/minimap_anchor.png"
SEARCH_REGION_SIZE = (300, 450)  # width, height

def find_icon_on_screen(icon_name, confidence=0.8):
    image_path = os.path.join(ASSETS_PATH, icon_name)

    try:
        # First locate the anchor
        anchor_location = pyautogui.locateOnScreen(ANCHOR_IMAGE_PATH, confidence=0.8)
        if not anchor_location:
            raise FileNotFoundError("Anchor image not found on screen.")

        region_left = anchor_location.left
        region_top = anchor_location.top
        region_width = SEARCH_REGION_SIZE[0]
        region_height = SEARCH_REGION_SIZE[1]

        # Take a screenshot of the defined region
        region = (
            int(region_left),
            int(region_top),
            int(region_width),
            int(region_height)
        )
        
        screenshot = pyautogui.screenshot(region=region)
        screenshot_cv = cv2.cvtColor(np.array(screenshot), cv2.COLOR_RGB2BGR)

        # Load the icon image
        needle = cv2.imread(image_path)
        if needle is None:
            raise FileNotFoundError(f"Icon image {icon_name} not found at {image_path}")

        if screenshot_cv.shape[0] < needle.shape[0] or screenshot_cv.shape[1] < needle.shape[1]:
            raise ValueError("Needle image is larger than search region.")

        # Match using template matching
        result = cv2.matchTemplate(screenshot_cv, needle, cv2.TM_CCOEFF_NORMED)
        min_val, max_val, min_loc, max_loc = cv2.minMaxLoc(result)

        print(f"Matching {icon_name}: {max_val:.4f}")
        if max_val >= confidence:
            x = region_left + max_loc[0]
            y = region_top + max_loc[1]
            return (int(x), int(y))
        else:
            raise pyautogui.ImageNotFoundException(f"{icon_name} not found with sufficient confidence.")
    except Exception as e:
        print(f"Unexpected error while locating {icon_name}: {e}")
        return None



# Example usage
if __name__ == "__main__":
    time.sleep(2)  # Give user time to switch to game screen
    icons_to_check = ["question.png", "star.png", "sword.png"]

    for icon in icons_to_check:
        coords = find_icon_on_screen(icon)
        if coords:
            print(f"{icon} → {coords}")
        else:
            print(f"{icon} → Not found")
