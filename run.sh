#!/usr/bin/env bash
# Inicia o Cortes Verticais. Uso: ./run.sh [video.mp4]
cd "$(dirname "$0")"
exec .venv/bin/python -m shorts_app "$@"
