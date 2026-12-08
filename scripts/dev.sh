#!/usr/bin/env bash
# Start the backend and frontend dev servers.
# Frontend: http://localhost:5173 (proxies /api to the backend). Backend: http://127.0.0.1:8000
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

(cd "$root/backend" && python -m uvicorn mltp.main:app --reload --port 8000) &
backend_pid=$!
trap 'kill "$backend_pid" 2>/dev/null || true' EXIT

cd "$root/frontend" && npm run dev
