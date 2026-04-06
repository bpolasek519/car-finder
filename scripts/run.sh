#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="/Users/brittaniepolasek/Projects/car-finder"
cd "$PROJECT_DIR"

uv run python main.py run
