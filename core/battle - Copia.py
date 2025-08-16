# core/battle.py
import time
import cv2
import numpy as np
import pyautogui
import keyboard
import os
from datetime import datetime
from pathlib import Path

from core.minimap import locate_battlelist_anchor, grab_screen

# ====== CONFIG ======
CREATURE_ICON_PATHS = ["assets/icon_male.png", "assets/icon_female.png"]
TARGETED_ICONS_FOLDER = "assets/TargetCreature"

# Row geometry (tune to your UI if needed)
ROW_HEIGHT = 40               # vertical spacing between rows
ROW_BOX_W = 160               # debug box width
ROW_BOX_H = 24                # debug box height

# Targeted icon crop (relative to row center we click)
ICON_CROP_SIZE = 22
ICON_OFF_X = -40              # left of row center
ICON_OFF_Y = +10              # slight down from row center

# HP bar crop (relative to row center we click)
HP_OFF_X = +20                # a bit to the right of the icon/name
HP_OFF_Y = +10
HP_W = 110
HP_H = 7

# Matching / detection thresholds
TM_SQDIFF_THRESH = 0.25       # <= means "targeted icon present"
HP_GREEN_RATIO_THRESH = 0.08  # >= means HP bar present (alive)
CONSECUTIVE_DEAD_NEEDED = 3   # require N consecutive dead frames to confirm kill
ROW_TIMEOUT_SEC = 7.0         # per-row attack window

# Debug controls
DEBUG_SAVE = True
DEBUG_DIR = Path("debug/battle")
DEBUG_MAX_FILES = 3000
# ====================


def _ts() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S-%f")


def _ensure_debug_dir():
    if DEBUG_SAVE:
        DEBUG_DIR.mkdir(parents=True, exist_ok=True)


def _prune_old_debug():
    if not DEBUG_SAVE or DEBUG_MAX_FILES is None:
        return
    files = sorted(DEBUG_DIR.glob("*.png"), key=lambda p: p.stat().st_mtime, reverse=True)
    for f in files[DEBUG_MAX_FILES:]:
        try:
            f.unlink()
        except Exception:
            pass


def _save_debug_image(name: str, img):
    if not DEBUG_SAVE or img is None:
        return
    _ensure_debug_dir()
    _prune_old_debug()
    safe = name.replace(" ", "_").replace("/", "_")
    out = DEBUG_DIR / f"{_ts()}_{safe}.png"
    try:
        cv2.imwrite(str(out), img)
    except Exception as e:
        print(f"[DEBUG] Failed to save {out}: {e}")


def _draw_box(img, pt1, pt2, color=(0, 255, 0), thick=2):
    cv2.rectangle(img, pt1, pt2, color, thick)


def _annotate(img, text, org=(5, 15)):
    try:
        cv2.putText(img, text, org, cv2.FONT_HERSHEY_SIMPLEX, 0.5,
                    (255, 255, 255), 1, cv2.LINE_AA)
    except Exception:
        pass


def find_rows():
    """
    Detect rows in the battle list using little gender icons; group into lines.
    Returns:
        player_row: (x, y) center of player's row (screen coords)
        enemies:    list[{'x':int,'y':int,'row':int}] sorted top->bottom
        region:     (left, top, right, bottom)
    """
    anchor = locate_battlelist_anchor()
    if anchor is None:
        print("Battle list anchor not found.")
        return None, [], None

    ax, ay = anchor
    width, height = 180, 220  # tune if needed to cover full list
    region = (ax, ay, ax + width, ay + height)

    screenshot = grab_screen(region)
    if screenshot is None:
        print("grab_screen returned None for battle region.")
        return None, [], region

    gray = cv2.cvtColor(screenshot, cv2.COLOR_BGR2GRAY)

    # template-match gender icons to find left edge of each row
    matches = []
    for path in CREATURE_ICON_PATHS:
        icon = cv2.imread(path)
        if icon is None:
            print(f"Error loading icon: {path}")
            continue
        icon_gray = cv2.cvtColor(icon, cv2.COLOR_BGR2GRAY)
        res = cv2.matchTemplate(gray, icon_gray, cv2.TM_CCOEFF_NORMED)
        loc = np.where(res >= 0.85)
        points = list(zip(*loc[::-1]))
        matches += points

    dbg = screenshot.copy()
    for pt in matches:
        _draw_box(dbg, (pt[0], pt[1]), (pt[0] + 16, pt[1] + 16), (0, 255, 255), 1)

    # cluster into rows
    matches_sorted = sorted(matches, key=lambda p: p[1])
    rows = {}
    for pt in matches_sorted:
        row_id = pt[1] // ROW_HEIGHT
        if row_id not in rows:
            rows[row_id] = (ax + pt[0], ay + pt[1])

    if not rows:
        _annotate(dbg, "No rows found")
        _save_debug_image("battle_region_no_rows", dbg)
        return None, [], region

    # Player assumed topmost row
    min_row = min(rows.keys())
    player_row = rows[min_row]

    # Mark rows
    for rid, (sx, sy) in rows.items():
        color = (0, 0, 255) if rid == min_row else (0, 255, 0)
        _draw_box(dbg, (sx - ax, sy - ay),
                  (sx - ax + ROW_BOX_W, sy - ay + ROW_BOX_H),
                  color, 2)
        _annotate(dbg, f"row {rid}{' (player)' if rid == min_row else ''}",
                  (sx - ax + 2, sy - ay + 14))
    _save_debug_image("battle_region_rows", dbg)

    enemies = [{"x": sx, "y": sy, "row": rid}
               for rid, (sx, sy) in sorted(rows.items(), key=lambda it: it[0])
               if rid != min_row]

    return player_row, enemies, region


def _safe_crop(img, left, top, w, h):
    if img is None: return None
    H, W = img.shape[:2]
    l = max(0, int(left)); t = max(0, int(top))
    r = min(W, l + int(w)); b = min(H, t + int(h))
    if r <= l or b <= t: return None
    return img[t:b, l:r]


def _crop_target_icon_area(battle_region, click_x, click_y, screen_img):
    """Crop the small icon area we test for 'targeted' state."""
    rl, rt = battle_region[0], battle_region[1]
    region_x = click_x - rl
    region_y = click_y - rt
    cx = region_x + ICON_OFF_X
    cy = region_y + ICON_OFF_Y
    crop = _safe_crop(screen_img, cx - ICON_CROP_SIZE // 2, cy - ICON_CROP_SIZE // 2,
                      ICON_CROP_SIZE, ICON_CROP_SIZE)
    _save_debug_image("candidate_icon_crop", crop)
    return crop


def _crop_hpbar_area(battle_region, click_x, click_y, screen_img):
    """Crop where the green HP bar should be for that row."""
    rl, rt = battle_region[0], battle_region[1]
    region_x = click_x - rl
    region_y = click_y - rt
    left = region_x + HP_OFF_X
    top = region_y + HP_OFF_Y
    hp = _safe_crop(screen_img, left, top, HP_W, HP_H)
    return hp


def _green_ratio(hp_img):
    """Return fraction of pixels in 'green' range in HSV."""
    if hp_img is None or hp_img.size == 0:
        return 0.0
    hsv = cv2.cvtColor(hp_img, cv2.COLOR_BGR2HSV)
    # Note: OpenCV H: 0..179; roughly 40..85 captures bright green range used by HP bars
    lower = np.array([40, 80, 80], dtype=np.uint8)
    upper = np.array([85, 255, 255], dtype=np.uint8)
    mask = cv2.inRange(hsv, lower, upper)
    ratio = float(cv2.countNonZero(mask)) / float(mask.size)
    return ratio


def is_targeting_active(crop, debug_label=None):
    """
    TM_SQDIFF_NORMED (lower is better). True if any template <= threshold.
    """
    if crop is None or crop.size == 0:
        return False

    best_min = 1.0
    best_name = None

    # Optional: edge preprocessing helps contrast-y HUDs
    try:
        crop_gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        crop_edges = cv2.Canny(crop_gray, 50, 150)
    except Exception:
        crop_edges = None

    for filename in os.listdir(TARGETED_ICONS_FOLDER):
        path = os.path.join(TARGETED_ICONS_FOLDER, filename)
        if not os.path.isfile(path):
            continue

        icon = cv2.imread(path, cv2.IMREAD_UNCHANGED)
        if icon is None:
            continue

        if icon.ndim == 3 and icon.shape[2] == 4:
            mask = icon[:, :, 3]
            icon_bgr = icon[:, :, :3]
        else:
            icon_bgr = icon
            mask = None

        # Edge-based matching if possible; otherwise raw BGR
        try:
            if crop_edges is not None:
                icon_gray = cv2.cvtColor(icon_bgr, cv2.COLOR_BGR2GRAY)
                icon_edges = cv2.Canny(icon_gray, 50, 150)
                res = cv2.matchTemplate(crop_edges, icon_edges, cv2.TM_SQDIFF_NORMED)
            else:
                res = cv2.matchTemplate(crop, icon_bgr, cv2.TM_SQDIFF_NORMED, mask=mask)
        except cv2.error:
            continue

        min_val, _, _, _ = cv2.minMaxLoc(res)
        if min_val < best_min:
            best_min = min_val
            best_name = filename

    # Debug annotate the crop
    if DEBUG_SAVE:
        dbg = crop.copy()
        _annotate(dbg, f"tm:{best_min:.3f} file:{best_name or 'n/a'}", (4, 14))
        tag = f"target_check_{debug_label}" if debug_label else "target_check"
        _save_debug_image(tag, dbg)

    return best_min <= TM_SQDIFF_THRESH


def _click_mark_and_cast(battle_region, x, y):
    """Click the target and cast skills once (F1-F4). Saves a debug tap marker."""
    if battle_region is not None:
        img = grab_screen(battle_region)
        if img is not None:
            lx = x - battle_region[0]
            ly = y - battle_region[1]
            _draw_box(img, (lx - 6, ly - 6), (lx + 6, ly + 6), (255, 0, 0), 2)
            _annotate(img, f"click @({x},{y})", (max(0, lx - 30), max(12, ly - 10)))
            _save_debug_image("click_target", img)

    pyautogui.click(x + 10, y + 10)
    time.sleep(0.22)

    for key in ["f1", "f2", "f3", "f4"]:
        keyboard.press(key); time.sleep(0.05); keyboard.release(key)
    time.sleep(0.30)


def attack_row_until_dead_or_timeout(row, battle_region, timeout_sec=ROW_TIMEOUT_SEC) -> bool:
    """
    Attack this row until confirmed dead (by 3 consecutive dead frames) or timeout.
    Dead frame = (no target icon) AND (no green HP bar).
    Returns True if confirmed dead before timeout.
    """
    x, y = row["x"], row["y"]
    _click_mark_and_cast(battle_region, x, y)

    start = time.time()
    dead_streak = 0

    while True:
        screen = grab_screen(battle_region)
        if screen is None:
            print("Warning: grab_screen returned None; skipping check cycle.")
            return False

        icon_crop = _crop_target_icon_area(battle_region, x, y, screen)
        hp_crop = _crop_hpbar_area(battle_region, x, y, screen)

        tm_alive = is_targeting_active(icon_crop, debug_label=f"r{row['row']}")
        green_ratio = _green_ratio(hp_crop)
        hp_alive = green_ratio >= HP_GREEN_RATIO_THRESH

        alive = tm_alive or hp_alive
        if not alive:
            dead_streak += 1
        else:
            dead_streak = 0

        # Debug panel for this frame
        if DEBUG_SAVE:
            panel = np.zeros((60, 220, 3), dtype=np.uint8)
            txt = f"row:{row['row']} alive:{alive} tm:{'Y' if tm_alive else 'N'} hp:{green_ratio:.2f} ds:{dead_streak}"
            _annotate(panel, txt, (6, 20))
            _save_debug_image("alive_metrics", panel)

        if dead_streak >= CONSECUTIVE_DEAD_NEEDED:
            print(f"Row {row['row']}: confirmed defeated (dead_streak={dead_streak}).")
            return True

        if time.time() - start >= timeout_sec:
            print(f"Row {row['row']}: timeout ({timeout_sec:.0f}s). Moving on.")
            return False

        # keep pressure on while alive
        for key in ["f1", "f2", "f3", "f4"]:
            keyboard.press(key); time.sleep(0.05); keyboard.release(key)
        time.sleep(0.30)


def click_and_attack_loop():
    """
    Policy:
      - Attack each detected creature row up to ROW_TIMEOUT_SEC; if not dead, immediately click the next row.
      - Iterate all rows; then rescan.
      - When only player + 1 enemy remain, retry up to 3 iterations (ROW_TIMEOUT_SEC each). If still not dead, stop.
    """
    while True:
        player_row, enemies, region = find_rows()

        if player_row is None and not enemies:
            print("No battle list detected. Sleeping 2s.")
            time.sleep(2)
            continue

        if not enemies:
            print("No enemies detected. Verifying in 3s...")
            time.sleep(3)
            _, enemies2, _ = find_rows()
            if not enemies2:
                print("Confirmed no enemies. Stopping.")
                break
            enemies = enemies2

        if len(enemies) == 1:
            print("Only one enemy remains. Engaging failsafe (max 3 iterations).")
            attempts = 0
            while attempts < 3:
                died = attack_row_until_dead_or_timeout(enemies[0], region, timeout_sec=ROW_TIMEOUT_SEC)
                if died:
                    break
                attempts += 1
            if attempts >= 3:
                print("Failsafe: 3 iterations with target still alive. Stopping attack execution.")
                return
            time.sleep(0.4)
            continue

        for row in enemies:
            _ = attack_row_until_dead_or_timeout(row, region, timeout_sec=ROW_TIMEOUT_SEC)

        time.sleep(0.4)


def attack_visible_creatures():
    print("Starting attack loop with robust alive/dead checks...")
    click_and_attack_loop()
