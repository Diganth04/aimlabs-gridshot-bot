"""
Gridshot Bot — AimLabs 3x3 Gridshot
Works with FPS mouse-capture by using raw relative mouse movements (win32api).

Requirements:
    pip install mss opencv-python numpy keyboard pywin32

Controls:
    F6  — Toggle ON / OFF
    F7  — Quit

HOW IT WORKS:
    AimLabs locks the OS cursor to the screen centre and reads RELATIVE mouse
    deltas — so pyautogui.moveTo() does nothing useful.
    This bot:
      1. Grabs a screenshot (mss is fast enough even with mouse lock)
      2. Finds the cyan ball centres in the image
      3. Computes the pixel offset from screen centre → ball centre
      4. Sends that offset as a raw relative mouse move (win32api INPUT struct)
      5. Sends a raw left-click
      6. Repeats — always picks the NEAREST ball to avoid wild swings
"""

import time
import threading
import ctypes
import numpy as np
import cv2
import mss
import keyboard

cv2.setUseOptimized(True)

# ── Win32 raw input structs ──────────────────────────────────────────────────
# We bypass pyautogui entirely and talk to Windows directly.

PUL = ctypes.POINTER(ctypes.c_ulong)

class MouseInput(ctypes.Structure):
    _fields_ = [
        ("dx",          ctypes.c_long),
        ("dy",          ctypes.c_long),
        ("mouseData",   ctypes.c_ulong),
        ("dwFlags",     ctypes.c_ulong),
        ("time",        ctypes.c_ulong),
        ("dwExtraInfo", PUL),
    ]

class InputUnion(ctypes.Structure):
    _fields_ = [("mi", MouseInput)]

class Input(ctypes.Structure):
    _fields_ = [("type", ctypes.c_ulong), ("ii", InputUnion)]

MOUSEEVENTF_MOVE       = 0x0001
MOUSEEVENTF_LEFTDOWN   = 0x0002
MOUSEEVENTF_LEFTUP     = 0x0004

def _send_input(*inputs):
    arr = (Input * len(inputs))(*inputs)
    ctypes.windll.user32.SendInput(len(inputs), arr, ctypes.sizeof(Input))

def move_relative(dx, dy):
    """Move mouse by (dx, dy) pixels — works inside FPS mouse capture."""
    extra = ctypes.c_ulong(0)
    inp = Input(
        type=0,
        ii=InputUnion(mi=MouseInput(
            dx=int(dx), dy=int(dy),
            mouseData=0,
            dwFlags=MOUSEEVENTF_MOVE,
            time=0,
            dwExtraInfo=ctypes.pointer(extra),
        ))
    )
    _send_input(inp)

def left_click():
    """Send a raw left mouse button down + up."""
    extra = ctypes.c_ulong(0)
    down = Input(type=0, ii=InputUnion(mi=MouseInput(
        dx=0, dy=0, mouseData=0,
        dwFlags=MOUSEEVENTF_LEFTDOWN,
        time=0, dwExtraInfo=ctypes.pointer(extra),
    )))
    up = Input(type=0, ii=InputUnion(mi=MouseInput(
        dx=0, dy=0, mouseData=0,
        dwFlags=MOUSEEVENTF_LEFTUP,
        time=0, dwExtraInfo=ctypes.pointer(extra),
    )))
    _send_input(down, up)

# ── CONFIG ───────────────────────────────────────────────────────────────────

# Your monitor resolution (MUST match what AimLabs renders at)
SCREEN_W = 1920
SCREEN_H = 1200   # set to your actual height (yours showed 1200)

# HSV colour range for the cyan balls
BALL_HSV_LOWER = np.array([85,  150, 150])
BALL_HSV_UPPER = np.array([100, 255, 255])

# Only scan the central play area instead of the full monitor. Tune these if a
# ball at the edge of your 3x3 grid is not being seen.
SEARCH_LEFT = 260
SEARCH_TOP = 120
SEARCH_W = 1400
SEARCH_H = 960

# Ignore blobs smaller than this (pixels²) — filters UI noise
MIN_BLOB_AREA = 500
MAX_BLOB_AREA = 30000
BALL_MERGE_RADIUS = 90

# Keep one shot per screenshot. The wrapper still matters because it preserves
# the extra fade wait from the best-scoring run when other targets are visible.
MAX_SNAPSHOT_SHOTS = 1

# Seconds to wait after moving before clicking (give move time to register)
MOVE_SETTLE_MS = 0.011   # raise toward 0.02-0.035 if shots begin missing

# After clicking, wait before next shot (let ball respawn animation start)
POST_CLICK_MS = 0.018

# Prevent double-clicking the same visible ball during its hit/despawn animation.
CLICKED_TARGET_IGNORE_MS = 0.28
CLICKED_TARGET_IGNORE_RADIUS = 120

# How far from screen centre the crosshair starts (usually 0 since game
# recentres it, but you can offset if your crosshair drifts)
CROSSHAIR_OFFSET_X = 0
CROSSHAIR_OFFSET_Y = 0

# ── Globals ──────────────────────────────────────────────────────────────────

running   = False
quit_flag = False
MORPH_KERNEL = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))

# ── Ball detection ───────────────────────────────────────────────────────────

def find_balls(frame_bgr, offset_x=0, offset_y=0):
    """Return list of absolute screen-space (cx, cy) ball centers."""
    hsv  = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, BALL_HSV_LOWER, BALL_HSV_UPPER)

    # One light open removes isolated pixels without the cost of contour work.
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, MORPH_KERNEL)
    count, labels, stats, centroids = cv2.connectedComponentsWithStats(mask, 8)

    blobs = []
    for i in range(1, count):
        area = stats[i, cv2.CC_STAT_AREA]
        if area < MIN_BLOB_AREA or area > MAX_BLOB_AREA:
            continue
        px, py = centroids[i]
        blobs.append((float(px) + offset_x, float(py) + offset_y, int(area)))
    return merge_ball_fragments(blobs)


def merge_ball_fragments(blobs):
    """Merge nearby cyan fragments into one ball center."""
    if not blobs:
        return []

    merge_radius_sq = BALL_MERGE_RADIUS * BALL_MERGE_RADIUS
    clusters = []
    for bx, by, area in sorted(blobs, key=lambda b: b[2], reverse=True):
        for cluster in clusters:
            cx = cluster["x"] / cluster["area"]
            cy = cluster["y"] / cluster["area"]
            if (bx - cx) ** 2 + (by - cy) ** 2 <= merge_radius_sq:
                cluster["x"] += bx * area
                cluster["y"] += by * area
                cluster["area"] += area
                break
        else:
            clusters.append({"x": bx * area, "y": by * area, "area": area})

    return [
        (int(cluster["x"] / cluster["area"]), int(cluster["y"] / cluster["area"]))
        for cluster in clusters
    ]


def remove_recently_clicked(balls, clicked_targets, now):
    """Drop balls that are still too close to a just-clicked target."""
    clicked_targets[:] = [
        target for target in clicked_targets
        if target[2] > now
    ]
    if not clicked_targets:
        return balls

    ignore_radius_sq = CLICKED_TARGET_IGNORE_RADIUS * CLICKED_TARGET_IGNORE_RADIUS
    filtered = []
    for bx, by in balls:
        if any((bx - tx) ** 2 + (by - ty) ** 2 <= ignore_radius_sq
               for tx, ty, _ in clicked_targets):
            continue
        filtered.append((bx, by))
    return filtered


def mark_click(clicked_targets, screen_x, screen_y):
    clicked_targets.append((
        screen_x,
        screen_y,
        time.perf_counter() + CLICKED_TARGET_IGNORE_MS,
    ))


def shoot_target(bx, by, cx, cy, clicked_targets):
    dx = bx - cx
    dy = by - cy

    if abs(dx) >= 2 or abs(dy) >= 2:
        move_relative(dx, dy)
        time.sleep(MOVE_SETTLE_MS)

    left_click()
    # After the relative aim move, a hit target lingers near the crosshair.
    # Ignore that center zone and move to a different ball.
    mark_click(clicked_targets, cx, cy)
    return dx, dy


def shoot_snapshot(balls, cx, cy, clicked_targets):
    """Shoot one confirmed target from the current screenshot."""
    remaining = list(balls)
    view_shift_x = 0
    view_shift_y = 0
    shots = 0

    while remaining and shots < MAX_SNAPSHOT_SHOTS:
        predicted = [
            (bx - view_shift_x, by - view_shift_y, bx, by)
            for bx, by in remaining
        ]
        px, py, original_x, original_y = min(
            predicted,
            key=lambda b: (b[0] - cx) ** 2 + (b[1] - cy) ** 2,
        )

        dx, dy = shoot_target(px, py, cx, cy, clicked_targets)
        view_shift_x += dx
        view_shift_y += dy
        shots += 1

        remaining = [
            (bx, by) for bx, by in remaining
            if bx != original_x or by != original_y
        ]
        if remaining:
            time.sleep(POST_CLICK_MS)

    return shots

# ── Bot loop ─────────────────────────────────────────────────────────────────

def bot_loop():
    global running, quit_flag

    # Screen centre = where the crosshair sits in AimLabs
    cx = SCREEN_W // 2 + CROSSHAIR_OFFSET_X
    cy = SCREEN_H // 2 + CROSSHAIR_OFFSET_Y

    monitor = {
        "left": SEARCH_LEFT,
        "top": SEARCH_TOP,
        "width": SEARCH_W,
        "height": SEARCH_H,
    }
    clicked_targets = []

    with mss.MSS() as sct:
        while not quit_flag:
            if not running:
                time.sleep(0.05)
                continue

            try:
                # Grab full screen
                raw   = sct.grab(monitor)
                frame = np.asarray(raw)[:, :, :3]   # BGR

                balls = find_balls(frame, SEARCH_LEFT, SEARCH_TOP)
                if not balls:
                    continue
                balls = remove_recently_clicked(balls, clicked_targets, time.perf_counter())
                if not balls:
                    time.sleep(0.004)
                    continue

                shoot_snapshot(balls, cx, cy, clicked_targets)
                time.sleep(POST_CLICK_MS)

            except Exception as e:
                print(f"\n  [!] Error: {e}")
                time.sleep(0.1)

# ── Main ─────────────────────────────────────────────────────────────────────

def main():
    global running, quit_flag

    print("=" * 52)
    print("  AimLabs Gridshot Bot  (relative-move edition)")
    print("=" * 52)
    print(f"  Screen assumed: {SCREEN_W}x{SCREEN_H}")
    print(f"  Search region:  {SEARCH_W}x{SEARCH_H} at ({SEARCH_LEFT}, {SEARCH_TOP})")
    print("  F6  — Toggle ON / OFF")
    print("  F7  — Quit")
    print()
    print("  SETUP CHECKLIST:")
    print("  1. Set SCREEN_W / SCREEN_H at top of script to your resolution")
    print("  2. Launch AimLabs → start 3x3 Gridshot")
    print("  3. Click into the game window so it has focus")
    print("  4. Alt-Tab back to this terminal, press F6 to start")
    print("     (the bot works even while AimLabs is the foreground app)")
    print("=" * 52)
    print("  Bot: OFF")

    t = threading.Thread(target=bot_loop, daemon=True)
    t.start()

    def toggle(e):
        global running
        running = not running
        print(f"\r  Bot: {'ON  🟢' if running else 'OFF 🔴'}    ", end="", flush=True)

    def stop(e):
        global quit_flag
        print("\n[Bot] Quitting...")
        quit_flag = True

    keyboard.on_press_key("F6", toggle)
    keyboard.on_press_key("F7", stop)

    while not quit_flag:
        time.sleep(0.1)

    print("[Bot] Stopped.")

if __name__ == "__main__":
    main()
