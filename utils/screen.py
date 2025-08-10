# src/utils/screen.py
import cv2
import numpy as np
from PIL import ImageGrab
import pyautogui
import time
import os

def find_image_on_screen(template_path, threshold=0.8):
    screen = np.array(ImageGrab.grab())
    screen_gray = cv2.cvtColor(screen, cv2.COLOR_RGB2GRAY)

    template = cv2.imread(template_path, cv2.IMREAD_GRAYSCALE)
    if template is None:
        raise FileNotFoundError(f"Template image not found at {template_path}")

    res = cv2.matchTemplate(screen_gray, template, cv2.TM_CCOEFF_NORMED)
    _, max_val, _, max_loc = cv2.minMaxLoc(res)

    if max_val >= threshold:
        return max_loc
    return None


def click_image(position, delay=0.1):
    """Simulates a mouse click at a given screen position."""
    x, y = position
    pyautogui.moveTo(x, y)
    pyautogui.click()
    time.sleep(delay)

def load_image(path):
    image = cv2.imread(path)
    if image is None:
        raise FileNotFoundError(f"Image not found: {path}")
    return image


def grab_screen(region=None):
    """Captures a screenshot of the entire screen or a given region."""
    screenshot = ImageGrab.grab(bbox=region)  # bbox = (x1, y1, x2, y2)
    return np.array(screenshot)

    
def find_template_in_image(haystack, needle, threshold=0.9, max_results=5):
    """Finds matching template(s) in a given image."""
    haystack_gray = cv2.cvtColor(haystack, cv2.COLOR_BGR2GRAY)
    needle_gray = cv2.cvtColor(needle, cv2.COLOR_BGR2GRAY)

    result = cv2.matchTemplate(haystack_gray, needle_gray, cv2.TM_CCOEFF_NORMED)
    locations = np.where(result >= threshold)
    points = list(zip(*locations[::-1]))

    # Return only top `max_results` by confidence
    matches = sorted(points, key=lambda pt: result[pt[1], pt[0]], reverse=True)
    return matches[:max_results]
