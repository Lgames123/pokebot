import time
import os
import threading
import keyboard
import pygetwindow as gw
from utils.find_icons import find_icon_on_screen
from utils.click_utils import click_at
from core.battle import attack_visible_creatures
from natsort import natsorted
from utils.healing import healing_loop

running = True

ASSETS_PATH = "assets/waypoints"
MAX_ICONS_TO_ITERATE = 8  # Arbitrary limit for how many PNGs to iterate

# Custom delay per icon (in seconds)
ICON_DELAYS = {
    "1.png": 15,
    "2.png": 15,
    "3.png": 15,
    "4.png": 15,
    "5.png": 15,
    "6.png": 15,
    "7.png": 15,
    "8.png": 19,
    "9.png": 15,
    "10.png": 15,
    "11.png": 15,
    "12.png": 15,
    "13.png": 15,
    "14.png": 15,
    "15.png": 15,
    "16.png": 15,
    "17.png": 15,
    "18.png": 15,
    "19.png": 15,
    "20.png": 15,
}
DEFAULT_DELAY = 15  # Default delay in seconds

def focus_game_window():
    for w in gw.getWindowsWithTitle("PokeWish - "):
        try:
            if w.isMinimized:
                w.restore()
            w.activate()
            print(f"[Focus] Brought window '{w.title}' to foreground.")
            return True
        except Exception as e:
            print(f"[Focus] Failed to focus window: {e}")
    print("[Focus] Game window not found.")
    return False

def monitor_escape_key():
    global running
    keyboard.wait("esc")
    print("\n[ESC] pressed. Stopping bot...")
    running = False

def main():
    global running
    print("Starting bot. Press ESC to stop.")

    threading.Thread(target=monitor_escape_key, daemon=True).start()
    threading.Thread(target=healing_loop, daemon=True).start()

    while running:
        focus_game_window()
        keyboard.press('3')
        time.sleep(0.05)
        keyboard.release('3')
        time.sleep(0.5)

        keyboard.press('1')
        time.sleep(0.05)
        keyboard.release('1')
        time.sleep(0.5)

        print("[Combat] Executing battle logic before icon search...")
        attack_visible_creatures()

        icons = natsorted(
            [f for f in os.listdir(ASSETS_PATH) if f.endswith(".png")]
        )[:MAX_ICONS_TO_ITERATE]

        for icon_name in icons:
            if not running:
                return

            print(f"Searching for icon: {icon_name}")
            coords = find_icon_on_screen(icon_name)

            if not running:
                return

            if coords:
                print(f"[{icon_name}] Found at {coords}. Clicking...")
                x, y = coords
                click_at(x, y)
                
                delay = ICON_DELAYS.get(icon_name, DEFAULT_DELAY)
                print(f"Waiting for {delay} seconds...")
                time.sleep(delay)

                if running:
                    print("[Combat] Executing battle logic after click...")
                    attack_visible_creatures()
            else:
                print(f"[{icon_name}] Not found on screen.")

if __name__ == "__main__":
    main()
