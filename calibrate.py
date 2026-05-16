"""
HSV Calibration Helper
Run this BEFORE the bot to find the correct HSV range for the cyan balls.

Usage:
    python calibrate.py

Then hover over a ball in AimLabs, note the printed HSV value,
and update BALL_HSV_LOWER / BALL_HSV_UPPER in gridshot_bot.py.

Requirements:
    pip install mss opencv-python numpy pyautogui
"""

import time
import numpy as np
import mss
import cv2
import pyautogui

print("Hover your mouse over a cyan ball in AimLabs...")
print("Press Ctrl+C to stop.\n")

with mss.mss() as sct:
    monitor = sct.monitors[1]

    while True:
        # Grab a tiny 10x10 region around the cursor
        cx, cy = pyautogui.position()
        region = {
            "left":   max(0, cx - 5),
            "top":    max(0, cy - 5),
            "width":  10,
            "height": 10,
        }

        raw   = sct.grab(region)
        frame = np.array(raw)[:, :, :3]   # BGR
        hsv   = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)

        # Median HSV of patch
        h = int(np.median(hsv[:, :, 0]))
        s = int(np.median(hsv[:, :, 1]))
        v = int(np.median(hsv[:, :, 2]))

        print(f"\rCursor: ({cx:4d},{cy:4d})  HSV under cursor: H={h:3d}  S={s:3d}  V={v:3d}   ", end="")
        time.sleep(0.1)