#!/usr/bin/env bash
set -euo pipefail
PORT="${PORT:-8000}"
exec python -m streamlit run app.py --server.address 0.0.0.0 --server.port "$PORT" --server.headless true --server.enableCORS true --server.enableXsrfProtection true
