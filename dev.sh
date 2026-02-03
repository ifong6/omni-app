#!/bin/bash

# Start both frontend and backend servers
echo "🚀 Starting development servers..."

# Run frontend and backend in parallel
(cd frontend && npm run dev) &
(cd backend && ../.venv/bin/python app.py) &

# Wait for both processes
wait
