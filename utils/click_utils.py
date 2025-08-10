import pyautogui
import time

def click_at(x, y, delay=0.1):
    """
    Clicks on the screen at the given (x, y) coordinate.

    Args:
        x (int): X-axis coordinate.
        y (int): Y-axis coordinate.
        delay (float): Optional delay before the click (default: 0.1s).
    """
    pyautogui.moveTo(x, y, duration=delay)
    pyautogui.click()
    print(f"Clicked at ({x}, {y})")
