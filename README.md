# AimLabs 3x3 Gridshot Bot

A Python bot for AimLabs 3x3 Gridshot. It detects the blue/cyan balls on screen, moves the mouse using raw Windows relative input, and clicks one confirmed target at a time.

This is tuned for accuracy first. The current stable behavior avoids double-clicking fading targets by ignoring the crosshair area briefly after each registered click.

## Features

- Works with FPS mouse capture using Win32 `SendInput`
- Fast screen capture with `mss`
- Blue ball detection using OpenCV HSV masking
- Scans only the central play area for better speed
- Ignores recently clicked/fading targets to reduce duplicate clicks
- Hotkeys to toggle and quit

## Requirements

- Windows
- Python 3.10+
- AimLabs running at the configured resolution

Install dependencies:

```powershell
pip install mss opencv-python numpy keyboard pywin32 pyautogui
```

`pyautogui` is only needed for `calibrate.py`.

## Files

- `gridshot.py` - main Gridshot bot
- `calibrate.py` - helper for checking HSV values under the cursor

## Usage

1. Open `gridshot.py`.
2. Confirm your resolution matches:

```python
SCREEN_W = 1920
SCREEN_H = 1200
```

3. Start AimLabs 3x3 Gridshot.
4. Click into the game window so it has focus.
5. Run the bot:

```powershell
python gridshot.py
```

6. Press `F6` to toggle the bot on/off.
7. Press `F7` to quit.

## Current Stable Tuning

These values produced the best recent baseline:

```python
MOVE_SETTLE_MS = 0.012
POST_CLICK_MS = 0.018
CLICKED_TARGET_IGNORE_MS = 0.28
CLICKED_TARGET_IGNORE_RADIUS = 120
MAX_SNAPSHOT_SHOTS = 1
```

If duplicate clicks return, increase `CLICKED_TARGET_IGNORE_MS` slightly.

If accuracy is high but score feels slow, try lowering `MOVE_SETTLE_MS` in small steps:

```python
MOVE_SETTLE_MS = 0.010
```

Avoid changing multiple values at once.

## Calibration

If the bot does not detect balls correctly, run:

```powershell
python calibrate.py
```

Hover over a blue/cyan ball and note the HSV value. Then adjust:

```python
BALL_HSV_LOWER = np.array([85, 150, 150])
BALL_HSV_UPPER = np.array([100, 255, 255])
```

## Notes

- The bot uses relative mouse movement because AimLabs captures the mouse like an FPS game.
- `pyautogui.moveTo()` will not work reliably in this mode.
- The search region is configured for a 1920x1200 setup:

```python
SEARCH_LEFT = 260
SEARCH_TOP = 120
SEARCH_W = 1400
SEARCH_H = 960
```

Adjust these if balls near the edge of your grid are missed.

## Disclaimer

This project is for experimentation and learning with computer vision and input automation. Use responsibly and follow the rules of any software or platform you use it with.
