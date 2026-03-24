#!/usr/bin/env bash
# Start frontend dev server. Press Ctrl-C to stop.

set -e

cd "$(dirname "$0")/frontend"

npx vite
