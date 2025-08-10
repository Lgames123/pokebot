# core/minimap.py
import cv2
import numpy as np
from PIL import ImageGrab
from utils.screen import find_image_on_screen

# Path to the reference image of the minimap title bar or corner
MINIMAP_ANCHOR_PATH = "assets/minimap_anchor.png"
BATTLELIST_ANCHOR_PATH = "assets/battlelist_anchor.png"

def locate_minimap_anchor():
    """Finds the position of the minimap anchor on the screen."""
    return find_image_on_screen(MINIMAP_ANCHOR_PATH)

def locate_battlelist_anchor():
    """Finds the position of the battle list anchor on the screen."""
    return find_image_on_screen(BATTLELIST_ANCHOR_PATH)

# Helper for cropping screen
def grab_screen(region=None):
    img = np.array(ImageGrab.grab(bbox=region))
    return cv2.cvtColor(img, cv2.COLOR_RGB2BGR)