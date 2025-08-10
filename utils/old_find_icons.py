import pyautogui
import time
import os

ASSETS_PATH = os.path.join("assets", "waypoints")

def find_icon_on_screen(icon_name, confidence=0.85):
    """
    Locate an icon image from the assets/waypoints folder on the screen and return (x, y) coordinates of its center.
    
    Args:
        icon_name (str): The filename of the icon image (e.g., "star.png").
        confidence (float): Matching confidence level (default 0.9).
    
    Returns:
        tuple: (x, y) coordinates if found, or None if not found.
    """
    image_path = os.path.join(ASSETS_PATH, icon_name)

    if not os.path.exists(image_path):
        raise FileNotFoundError(f"Icon image not found: {image_path}")

    print(f"Searching for: {icon_name}")
    
    try:
        location = pyautogui.locateOnScreen(image_path, confidence=confidence)
        if location:
            center = pyautogui.center(location)
            print(f"Found {icon_name} at: ({center.x}, {center.y})")
            return center.x, center.y
        else:
            print(f"{icon_name} not found on screen.")
            return None
    except pyautogui.ImageNotFoundException:
        print(f"ImageNotFoundException: {icon_name} not found with sufficient confidence.")
        return None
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
