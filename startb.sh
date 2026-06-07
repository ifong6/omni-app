#!/usr/bin/env bash
# Start all backend servers. Press Ctrl-C to stop.

set -e

cd "$(dirname "$0")/backend"

trap 'echo "Stopping servers..."; kill 0' INT TERM

python -m app &
python -m main_server &
python -m finance_agent_server &
python feature/voice-agent/server.py &

wait
