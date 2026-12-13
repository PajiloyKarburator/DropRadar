@echo off
chcp 65001 > nul
rem DropRadar: установка и запуск одной командой (Windows)
cd /d "%~dp0"

where py > nul 2>&1 && (set PY=py -3) || (set PY=python)

if not exist ".venv\Scripts\python.exe" (
  echo [1/3] Создаём виртуальное окружение...
  %PY% -m venv .venv || goto :nopython
)
echo [2/3] Устанавливаем зависимости (первый раз — пара минут)...
".venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r requirements.txt || goto :pipfail

set PYTHONPATH=%~dp0src
if not exist "models\model.pkl" (
  echo Готовим демо-данные и модель...
  ".venv\Scripts\python.exe" -m dropradar demo || goto :end
)
echo [3/3] Запускаем DropRadar: http://127.0.0.1:8000  (закройте окно, чтобы остановить)
".venv\Scripts\python.exe" -m dropradar serve --open
goto :end

:nopython
echo Не найден Python 3.11+. Установите его с https://www.python.org/downloads/ (отметьте "Add Python to PATH").
goto :end
:pipfail
echo Не удалось установить зависимости. Проверьте подключение к интернету и запустите start.bat ещё раз.
:end
pause
