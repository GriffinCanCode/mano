# Mano 🖐️

**Hand Gesture Control System for macOS**

Control your entire Mac with natural hand gestures. Grab windows and drag them across screens, tap to click, swipe to navigate, and more.

## Features

- **🎯 Cursor Control** - Point with your index finger to move the cursor
- **👆 Tap to Click** - Quick finger tap for left/right clicks
- **✊ Grab & Drag** - Make a fist to grab windows and drag them
- **🤏 Pinch to Scroll** - Pinch gesture for smooth scrolling
- **👋 Swipe Navigation** - Swipe gestures for desktop switching
- **✌️ Two-Finger Zoom** - Pinch in/out for zoom control

## Architecture

```
mano/
├── vision/          # Camera capture & hand tracking
├── gestures/        # Gesture recognition & state machines
├── controls/        # macOS system control (mouse, windows, keyboard)
├── mapping/         # Gesture-to-action configuration
├── ui/              # Visual feedback overlay
└── main.py          # Entry point & orchestration
```

## Installation

```bash
# Create virtual environment
python3 -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

## Permissions Required

For full functionality, grant these permissions in **System Preferences > Privacy & Security**:

1. **Camera** - For hand tracking via webcam
2. **Accessibility** - For mouse/keyboard control
3. **Screen Recording** - For window management (optional)

## Usage

```bash
# Activate virtual environment
source .venv/bin/activate

# Run Mano
python3 main.py

# Run with debug visualization
python3 main.py --debug

# Run with specific camera
python3 main.py --camera 0
```

## Gesture Reference

| Gesture | Action | Description |
|---------|--------|-------------|
| Point (index finger) | Move cursor | Extend index finger, cursor follows |
| Tap | Click | Quick downward motion with index finger |
| Double tap | Double click | Two quick taps |
| Fist | Grab/Drag | Close hand to grab, move to drag |
| Open palm | Release | Open hand to release grabbed item |
| Pinch | Scroll | Pinch thumb+index, move up/down to scroll |
| Swipe left/right | Switch desktop | Open palm swipe motion |
| Two fingers up | Scroll up | Two fingers extended, move up |
| Peace sign + tap | Right click | Peace sign with tap motion |

## Configuration

Edit `config.yaml` to customize:

```yaml
sensitivity:
  cursor_speed: 1.5
  scroll_speed: 1.0
  
gestures:
  grab_threshold: 0.7
  tap_velocity: 200
  
camera:
  index: 0
  width: 640
  height: 480
  fps: 30
```

## License

MIT
