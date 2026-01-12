#!/bin/bash
# Kill Mano backend processes (Python + WebSocket port 9876)

echo "🔪 Killing Mano backend..."

# Kill processes on WebSocket port 9876
if lsof -ti:9876 > /dev/null 2>&1; then
    lsof -ti:9876 | xargs kill -9 2>/dev/null
    echo "   ✓ Killed processes on port 9876"
else
    echo "   - Port 9876 not in use"
fi

# Kill main.py processes
if pgrep -f "python.*main.py" > /dev/null 2>&1; then
    pkill -9 -f "python.*main.py" 2>/dev/null
    echo "   ✓ Killed main.py processes"
else
    echo "   - No main.py processes running"
fi

echo "✅ Backend cleanup complete"
