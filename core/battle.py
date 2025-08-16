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
TARGETED_ICONS_FOLDER = "assets/TargetCreature"  # kept for compatibility (icon match is secondary)

# Row geometry (tune to your UI if needed)
ROW_HEIGHT = 40
ROW_BOX_W = 160
ROW_BOX_H = 24

# Target-ring crop (relative to row center we click)
# Bigger to fully include the white/red circle around the icon
ICON_CROP_SIZE = 34
ICON_OFF_X = -40
ICON_OFF_Y = +10

# HP bar crop (relative to row center we click)
HP_OFF_X = +20
HP_OFF_Y = +10
HP_W = 110
HP_H = 7

# Detection thresholds
TM_SQDIFF_THRESH = 0.25            # legacy icon template check (lower is better)
HP_BAR_RATIO_THRESH = 0.06         # union-of-color mask ratio to count HP present
CONSECUTIVE_DEAD_NEEDED = 3
ROW_TIMEOUT_NOCHANGE_SEC = 7.0      # 7s without HP change -> move to next row
HP_CHANGE_EPS = 0.01                # minimum change in HP ratio to reset timer

# HSV ranges (OpenCV H: 0..179)
HP_HSV_RANGES = [
    (np.array([40, 80, 70], dtype=np.uint8),  np.array([85, 255, 255], dtype=np.uint8)),   # green
    (np.array([20, 80, 70], dtype=np.uint8),  np.array([39, 255, 255], dtype=np.uint8)),   # yellow
    (np.array([0,  90, 70], dtype=np.uint8),  np.array([10, 255, 255], dtype=np.uint8)),   # red lobe 1
    (np.array([170,90, 70], dtype=np.uint8),  np.array([179,255, 255], dtype=np.uint8)),   # red lobe 2
]

# Ring color masks (around the gender/creature icon)
RING_RED = [
    (np.array([0, 120, 70], dtype=np.uint8),  np.array([10, 255, 255], dtype=np.uint8)),
    (np.array([170,120,70], dtype=np.uint8),  np.array([179,255,255], dtype=np.uint8)),
]
# “White” = low saturation + high value; raise S upper bound a touch to catch slightly gray/anti-aliased edges
RING_WHITE = (np.array([0, 0, 190], dtype=np.uint8), np.array([179, 60, 255], dtype=np.uint8))

# Because we measure only on the thin ring band, these can be small
RING_RED_RATIO_ON = 0.05
RING_WHITE_RATIO_ON = 0.05

# Debug controls
DEBUG_SAVE = False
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
        try: f.unlink()
        except Exception: pass


def _save_debug_image(name: str, img):
    if not DEBUG_SAVE or img is None:
        return
    _ensure_debug_dir()
    _prune_old_debug()
    out = DEBUG_DIR / f"{_ts()}_{name.replace(' ','_')}.png"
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


def _safe_crop(img, left, top, w, h):
    if img is None: return None
    H, W = img.shape[:2]
    l = max(0, int(left)); t = max(0, int(top))
    r = min(W, l + int(w)); b = min(H, t + int(h))
    if r <= l or b <= t: return None
    return img[t:b, l:r]


def find_rows():
    """
    Detect rows in the battle list using small gender icons; group into lines.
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
    width, height = 180, 220
    region = (ax, ay, ax + width, ay + height)

    screenshot = grab_screen(region)
    if screenshot is None:
        print("grab_screen returned None for battle region.")
        return None, [], region

    gray = cv2.cvtColor(screenshot, cv2.COLOR_BGR2GRAY)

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

    min_row = min(rows.keys())
    player_row = rows[min_row]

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


def _crop_icon_area(battle_region, click_x, click_y, screen_img):
    """Crop the icon+ring area we use to classify hover/target states."""
    rl, rt = battle_region[0], battle_region[1]
    region_x = click_x - rl
    region_y = click_y - rt
    cx = region_x + ICON_OFF_X
    cy = region_y + ICON_OFF_Y
    crop = _safe_crop(screen_img, cx - ICON_CROP_SIZE // 2, cy - ICON_CROP_SIZE // 2,
                      ICON_CROP_SIZE, ICON_CROP_SIZE)
    _save_debug_image("icon_ring_crop", crop)
    return crop


def _crop_hpbar_area(battle_region, click_x, click_y, screen_img):
    rl, rt = battle_region[0], battle_region[1]
    region_x = click_x - rl
    region_y = click_y - rt
    left = region_x + HP_OFF_X
    top = region_y + HP_OFF_Y
    hp = _safe_crop(screen_img, left, top, HP_W, HP_H)
    return hp


def _hp_bar_ratio(hp_img):
    if hp_img is None or hp_img.size == 0:
        return 0.0
    hsv = cv2.cvtColor(hp_img, cv2.COLOR_BGR2HSV)
    union = None
    for lower, upper in HP_HSV_RANGES:
        mask = cv2.inRange(hsv, lower, upper)
        union = mask if union is None else cv2.bitwise_or(union, mask)
    ratio = float(cv2.countNonZero(union)) / float(union.size)
    return ratio


def _make_annulus_mask(size: int, thickness_px: int = 4):
    """Create a boolean annulus mask centered in a square image of given size."""
    r2 = (size // 2) - 1
    r1 = max(1, r2 - thickness_px)
    Y, X = np.ogrid[:size, :size]
    cx = cy = size // 2
    dist2 = (X - cx) ** 2 + (Y - cy) ** 2
    mask_outer = dist2 <= (r2 * r2)
    mask_inner = dist2 >= (r1 * r1)
    annulus = np.logical_and(mask_outer, mask_inner).astype(np.uint8) * 255
    return annulus


# precompute annulus for the icon crop size
_ANNULUS = _make_annulus_mask(ICON_CROP_SIZE, thickness_px=4)


def classify_target_state(icon_crop) -> str:
    """
    Returns: "red" (targeted), "white" (hover), or "none".
    Uses HSV masks measured ONLY on a thin circular band (annulus) to avoid
    contamination by the gray interior of the icon.
    """
    if icon_crop is None or icon_crop.size == 0:
        return "none"

    # Resize to expected size if needed (rare but safe)
    if icon_crop.shape[0] != ICON_CROP_SIZE or icon_crop.shape[1] != ICON_CROP_SIZE:
        icon_crop = cv2.resize(icon_crop, (ICON_CROP_SIZE, ICON_CROP_SIZE), interpolation=cv2.INTER_LINEAR)

    hsv = cv2.cvtColor(icon_crop, cv2.COLOR_BGR2HSV)

    # Red ring ratio on annulus
    red_union = None
    for lower, upper in RING_RED:
        mask = cv2.inRange(hsv, lower, upper)
        red_union = mask if red_union is None else cv2.bitwise_or(red_union, mask)
    red_on_ring = cv2.bitwise_and(red_union, _ANNULUS)
    red_ratio = float(cv2.countNonZero(red_on_ring)) / float(cv2.countNonZero(_ANNULUS))

    # White ring ratio on annulus
    white_mask = cv2.inRange(hsv, RING_WHITE[0], RING_WHITE[1])
    white_on_ring = cv2.bitwise_and(white_mask, _ANNULUS)
    white_ratio = float(cv2.countNonZero(white_on_ring)) / float(cv2.countNonZero(_ANNULUS))

    # Decide
    if red_ratio >= RING_RED_RATIO_ON:
        state = "red"
    elif white_ratio >= RING_WHITE_RATIO_ON:
        state = "white"
    else:
        state = "none"

    # Debug overlay: draw the annulus and numbers
    if DEBUG_SAVE:
        dbg = icon_crop.copy()
        dbg_ann = cv2.cvtColor(_ANNULUS, cv2.COLOR_GRAY2BGR)
        dbg = cv2.addWeighted(dbg, 1.0, dbg_ann, 0.3, 0)
        _annotate(dbg, f"ring red:{red_ratio:.2f} white:{white_ratio:.2f} -> {state}", (2, 14))
        _save_debug_image(f"ring_state_{state}", dbg)

    return state


def _click_mark(battle_region, x, y, label="click"):
    if battle_region is not None:
        img = grab_screen(battle_region)
        if img is not None:
            lx = x - battle_region[0]
            ly = y - battle_region[1]
            _draw_box(img, (lx - 6, ly - 6), (lx + 6, ly + 6), (255, 0, 0), 2)
            _annotate(img, f"{label} @({x},{y})", (max(0, lx - 30), max(12, ly - 10)))
            _save_debug_image(label, img)


def _ensure_targeted(battle_region, x, y, settle_ms=350, retries=4) -> str:
    """
    Make sure the row is actually targeted (red ring).
    Click up to 'retries' times, pausing 'settle_ms' between checks.
    Returns final state: "red"|"white"|"none"
    """
    state = "none"
    for i in range(retries):
        _click_mark(battle_region, x, y, label=f"click_try{i+1}")
        pyautogui.click(x + 10, y + 10)
        time.sleep(settle_ms / 1000.0)

        screen = grab_screen(battle_region)
        icon_crop = _crop_icon_area(battle_region, x, y, screen)
        state = classify_target_state(icon_crop)
        if state == "red":
            return "red"
    return state


def attack_row_until_dead_or_timeout(row, battle_region) -> bool:
    """
    Attack this row until confirmed dead (3 consecutive dead frames) OR
    until no HP bar change is detected for ROW_TIMEOUT_NOCHANGE_SEC seconds.
    Dead frame = (ring state == 'none') AND (no HP bar of any color).
    Returns True if confirmed dead before timeout.
    """
    x, y = row["x"], row["y"]

    # Ensure we truly have the target (red ring). If hover/none, keep clicking.
    state = _ensure_targeted(battle_region, x, y, settle_ms=300, retries=4)

    dead_streak = 0
    last_hp_ratio = None
    last_change_time = time.time()

    while True:
        screen = grab_screen(battle_region)
        if screen is None:
            print("Warning: grab_screen returned None; skipping check cycle.")
            return False

        icon_crop = _crop_icon_area(battle_region, x, y, screen)
        state = classify_target_state(icon_crop)

        hp_crop = _crop_hpbar_area(battle_region, x, y, screen)
        hp_ratio = _hp_bar_ratio(hp_crop)
        hp_alive = hp_ratio >= HP_BAR_RATIO_THRESH

        # HP change tracking (resets 7s timer)
        if last_hp_ratio is None:
            last_hp_ratio = hp_ratio
        else:
            if abs(hp_ratio - last_hp_ratio) > HP_CHANGE_EPS:
                last_change_time = time.time()
                last_hp_ratio = hp_ratio

        # Alive logic: ring (red/white) OR HP bar present means still alive
        alive = (state in ("red", "white")) or hp_alive

        # Death streak: require ring none + no HP bar
        if (state == "none") and (not hp_alive):
            dead_streak += 1
        else:
            dead_streak = 0

        # Debug panel
        if DEBUG_SAVE:
            panel = np.zeros((64, 420, 3), dtype=np.uint8)
            txt = (f"row:{row['row']} state:{state} hp:{hp_ratio:.2f} "
                   f"alive:{alive} ds:{dead_streak} "
                   f"nochg:{time.time()-last_change_time:.1f}s")
            _annotate(panel, txt, (6, 22))
            _save_debug_image("alive_metrics", panel)

        # Confirmed dead?
        if dead_streak >= CONSECUTIVE_DEAD_NEEDED:
            print(f"Row {row['row']}: confirmed defeated.")
            return True

        # No HP change for N seconds? Move on.
        if time.time() - last_change_time >= ROW_TIMEOUT_NOCHANGE_SEC:
            print(f"Row {row['row']}: no HP change for {ROW_TIMEOUT_NOCHANGE_SEC:.0f}s. Moving on.")
            return False

        # If not actually targeted, re-ensure targeting
        if state != "red":
            state = _ensure_targeted(battle_region, x, y, settle_ms=250, retries=2)
            time.sleep(0.12)
            continue

        # We're targeted -> cast
        for key in ["f1", "f2", "f3", "f4"]:
            keyboard.press(key); time.sleep(0.05); keyboard.release(key)
        time.sleep(0.30)


def click_and_attack_loop():
    """
    Policy:
      - Attack each detected creature row; if no HP change for 7s, click next row.
      - Iterate all rows; rescan after a short delay.
      - When only player + 1 enemy remain, retry up to 3 iterations; if still not dead, stop.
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
                died = attack_row_until_dead_or_timeout(enemies[0], region)
                if died:
                    break
                attempts += 1
            if attempts >= 3:
                print("Failsafe: 3 iterations with target still alive. Stopping attack execution.")
                return
            time.sleep(0.4)
            continue

        for row in enemies:
            _ = attack_row_until_dead_or_timeout(row, region)

        time.sleep(0.4)


def attack_visible_creatures():
    print("Starting attack loop with ring-annulus targeting + HP-change timeout...")
    click_and_attack_loop()
