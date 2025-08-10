# core/cavebot.py
import json
import pyautogui
import time

WAYPOINT_FILE = "waypoints_runtime.json"

def run_cavebot():
    with open(WAYPOINT_FILE, "r") as f:
        waypoints = json.load(f)

    print(f"Running cavebot with {len(waypoints)} waypoints.")
    for i, wp in enumerate(waypoints):
        x, y = wp["x"], wp["y"]
        print(f"[{i+1}/{len(waypoints)}] Clicking ({x}, {y})")
        pyautogui.moveTo(x, y)
        pyautogui.click()
        time.sleep(19)  # default 30s delay per waypoint

    print("Finished cavebot cycle.")
