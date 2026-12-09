#!/usr/bin/env bash
# Inicia o ShortCort. Uso: ./run.sh [video.mp4]
cd "$(dirname "$0")"
exec .venv/bin/python -m shorts_app "$@"
