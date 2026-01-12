#!/bin/bash
# Kill Mano Electron frontend processes

echo "🔪 Killing Mano frontend..."

# Kill Electron processes for mano-overlay
if pgrep -f "Electron.*mano-overlay" > /dev/null 2>&1; then
    pkill -9 -f "Electron.*mano-overlay" 2>/dev/null
    echo "   ✓ Killed Electron mano-overlay processes"
else
    echo "   - No Electron mano-overlay processes running"
fi

# Kill any npm processes in overlay-electron
if pgrep -f "npm.*overlay-electron" > /dev/null 2>&1; then
    pkill -9 -f "npm.*overlay-electron" 2>/dev/null
    echo "   ✓ Killed npm overlay-electron processes"
else
    echo "   - No npm overlay-electron processes running"
fi

# Kill electron processes more broadly (fallback)
if pgrep -f "[E]lectron.*dist/main.js" > /dev/null 2>&1; then
    pkill -9 -f "[E]lectron.*dist/main.js" 2>/dev/null
    echo "   ✓ Killed Electron dist/main.js processes"
fi

echo "✅ Frontend cleanup complete"
