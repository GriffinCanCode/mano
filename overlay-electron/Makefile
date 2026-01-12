# Mano Electron Overlay
# =====================

.PHONY: dev build start install clean kill help

# Start in dev mode
dev:
	@echo "⚛️  Starting Electron overlay in dev mode..."
	@npm run dev

# Build TypeScript
build:
	@echo "🔨 Building TypeScript..."
	@npm run build

# Start production
start:
	@echo "🚀 Starting Electron overlay..."
	@npm start

# Install dependencies
install:
	@echo "📦 Installing dependencies..."
	@npm install

# Clean build artifacts
clean:
	@echo "🧹 Cleaning..."
	@rm -rf dist
	@echo "✅ Clean complete"

# Kill Electron processes
kill:
	@echo "🔪 Killing Electron processes..."
	@$(CURDIR)/scripts/kill-frontend.sh

# Watch mode
watch:
	@echo "👀 Starting TypeScript watch mode..."
	@npm run watch

# Help
help:
	@echo "Mano Electron Overlay Commands:"
	@echo "  make dev     - Start in development mode"
	@echo "  make build   - Build TypeScript"
	@echo "  make start   - Start production build"
	@echo "  make install - Install npm dependencies"
	@echo "  make clean   - Clean dist directory"
	@echo "  make kill    - Kill Electron processes"
	@echo "  make watch   - Start TypeScript watch mode"
