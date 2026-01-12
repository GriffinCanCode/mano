# Mano - Hand Gesture Control System
# ===================================

.PHONY: dev backend frontend kill-backend kill-frontend kill-all install install-backend install-frontend build clean

# Default target
all: dev

# Start both backend and frontend simultaneously
dev:
	@echo "🚀 Starting Mano (backend + frontend)..."
	@$(MAKE) -j2 backend frontend

# Start Python backend (hand tracking + WebSocket server)
backend:
	@echo "🐍 Starting Python backend..."
	@cd $(CURDIR) && source .venv/bin/activate && python3 main.py

# Start Electron frontend overlay
frontend:
	@echo "⚛️  Starting Electron frontend..."
	@cd $(CURDIR)/overlay-electron && npm run dev

# Kill backend processes (Python + WebSocket port 9876)
kill-backend:
	@echo "🔪 Killing backend..."
	@$(CURDIR)/scripts/kill-backend.sh

# Kill frontend processes (Electron)
kill-frontend:
	@echo "🔪 Killing frontend..."
	@$(CURDIR)/overlay-electron/scripts/kill-frontend.sh

# Kill everything
kill-all: kill-backend kill-frontend
	@echo "✅ All processes killed"

# Install all dependencies
install: install-backend install-frontend
	@echo "✅ All dependencies installed"

# Install Python dependencies
install-backend:
	@echo "📦 Installing Python dependencies..."
	@python3 -m venv .venv || true
	@source .venv/bin/activate && pip install -r requirements.txt

# Install Node dependencies
install-frontend:
	@echo "📦 Installing Node dependencies..."
	@cd $(CURDIR)/overlay-electron && npm install

# Build Electron app
build:
	@echo "🔨 Building Electron app..."
	@cd $(CURDIR)/overlay-electron && npm run build

# Clean build artifacts
clean:
	@echo "🧹 Cleaning..."
	@rm -rf overlay-electron/dist
	@find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	@echo "✅ Clean complete"

# Help
help:
	@echo "Mano Makefile Commands:"
	@echo "  make dev          - Start backend + frontend simultaneously"
	@echo "  make backend      - Start Python backend only"
	@echo "  make frontend     - Start Electron frontend only"
	@echo "  make kill-backend - Kill backend processes (port 9876)"
	@echo "  make kill-frontend- Kill Electron processes"
	@echo "  make kill-all     - Kill all Mano processes"
	@echo "  make install      - Install all dependencies"
	@echo "  make build        - Build Electron app"
	@echo "  make clean        - Clean build artifacts"
