#!/bin/bash
# Mano Setup Script
# Sets up the virtual environment and installs dependencies

set -e

echo "🖐️  Mano Setup"
echo "=============="

# Check Python version
PYTHON_VERSION=$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
echo "📦 Python version: $PYTHON_VERSION"

# Create virtual environment
if [ ! -d ".venv" ]; then
    echo "🔧 Creating virtual environment..."
    python3 -m venv .venv
fi

# Activate
echo "🔌 Activating virtual environment..."
source .venv/bin/activate

# Upgrade pip
echo "📥 Upgrading pip..."
pip install --upgrade pip -q

# Install dependencies
echo "📦 Installing dependencies..."
pip install -r requirements.txt

echo ""
echo "✅ Setup complete!"
echo ""
echo "To run Mano:"
echo "  source .venv/bin/activate"
echo "  python3 main.py"
echo ""
echo "⚠️  Don't forget to grant permissions in System Preferences:"
echo "  • Camera (for hand tracking)"
echo "  • Accessibility (for mouse/keyboard control)"
