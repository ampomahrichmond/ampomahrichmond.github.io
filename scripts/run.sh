#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════════════════
# Options Alpha Engine - Quick Start Script
# ═══════════════════════════════════════════════════════════════════════════════

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

cd "$PROJECT_DIR"

# Check for .env
if [ ! -f .env ]; then
    echo "ERROR: .env file not found!"
    echo "Copy .env.example to .env and add your Alpaca API credentials."
    exit 1
fi

# Create logs directory
mkdir -p logs

# Check if virtual environment exists
if [ ! -d .venv ]; then
    echo "Creating virtual environment..."
    python3 -m venv .venv
fi

# Activate and install
source .venv/bin/activate
pip install -q -e ".[dev]"

# Run the engine
echo ""
echo "Starting Options Alpha Engine..."
echo ""
options-bot "$@"
