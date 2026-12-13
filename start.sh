#!/usr/bin/env bash
# DropRadar: установка и запуск одной командой (Linux / macOS)
set -e
cd "$(dirname "$0")"
PY=${PYTHON:-python3}
if [ ! -x .venv/bin/python ]; then
  echo "[1/3] Создаём виртуальное окружение..."
  "$PY" -m venv .venv
fi
echo "[2/3] Устанавливаем зависимости (первый раз — пара минут)..."
.venv/bin/python -m pip install -q --disable-pip-version-check -r requirements.txt
export PYTHONPATH="$PWD/src"
if [ ! -f models/model.pkl ]; then
  echo "Готовим демо-данные и модель..."
  .venv/bin/python -m dropradar demo
fi
echo "[3/3] Запускаем DropRadar: http://127.0.0.1:8000  (Ctrl+C — остановить)"
exec .venv/bin/python -m dropradar serve --open
