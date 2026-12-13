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

rem Интерфейс должен лежать собранным в frontend\dist. Если его нет, пробуем собрать сами
if not exist "frontend\dist\index.html" (
  where npm > nul 2>&1 || goto :nodist
  echo Собираем интерфейс: нужен Node.js, первый раз это займёт пару минут...
  pushd frontend
  call npm ci --no-audit --no-fund || (popd & goto :nodist)
  call npm run build || (popd & goto :nodist)
  popd
)
if not exist "models\model.pkl" (
  echo Готовим демо-данные и модель...
  ".venv\Scripts\python.exe" -m dropradar demo || goto :end
)
echo [3/3] Запускаем DropRadar: http://127.0.0.1:8000  (закройте окно, чтобы остановить)
".venv\Scripts\python.exe" -m dropradar serve --open
goto :end

:nodist
echo Не найден собранный интерфейс (папка frontend\dist), и собрать его не удалось.
echo Скачайте проект заново с GitHub или установите Node.js с https://nodejs.org и запустите start.bat ещё раз.
goto :end
:nopython
echo Не найден Python 3.11+. Установите его с https://www.python.org/downloads/ (отметьте "Add Python to PATH").
goto :end
:pipfail
echo Не удалось установить зависимости. Проверьте подключение к интернету и запустите start.bat ещё раз.
:end
pause
