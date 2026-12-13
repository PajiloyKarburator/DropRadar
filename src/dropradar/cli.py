"""Командная строка: python -m dropradar <команда>.

  demo   — сгенерировать демо-набор и обучить модель
  ibm    — посчитать метрики на IBM AML (файлы в data/raw/)
  serve  — запустить веб-приложение
"""

from __future__ import annotations

import argparse
import sys


def _open_when_ready(url: str, timeout: float = 180.0) -> None:
    """Открывает браузер, только когда сервер уже отвечает (данные и модель загружены)."""
    import time
    import urllib.request
    import webbrowser

    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with urllib.request.urlopen(f"{url}/api/stats", timeout=2) as r:
                if r.status == 200:
                    print(f"Готово! Открываем {url}")
                    webbrowser.open(url)
                    return
        except Exception:
            pass
        time.sleep(0.5)
    print(f"Сервер долго не отвечает. Откройте вручную: {url}")


def main(argv: list[str] | None = None) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="dropradar", description="Выявление дропперов по графу переводов")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("demo", help="сгенерировать демо-данные и обучить модель")
    ibm = sub.add_parser("ibm", help="метрики на IBM AML")
    ibm.add_argument("--csv", default="data/raw/HI-Small_Trans.csv")
    ibm.add_argument("--patterns", default="data/raw/HI-Small_Patterns.txt")
    ibm.add_argument("--max-rows", type=int, default=None, help="взять только первые N строк")
    srv = sub.add_parser("serve", help="запустить приложение")
    srv.add_argument("--host", default="127.0.0.1")
    srv.add_argument("--port", type=int, default=8000)
    srv.add_argument("--open", action="store_true", help="открыть браузер")
    args = ap.parse_args(argv)

    if args.cmd == "demo":
        from dropradar.pipeline import build_demo

        build_demo()
    elif args.cmd == "ibm":
        from dropradar.pipeline import evaluate_ibm

        evaluate_ibm(args.csv, args.patterns, args.max_rows)
    elif args.cmd == "serve":
        import threading

        import uvicorn

        url = f"http://{args.host}:{args.port}"
        if args.open:
            threading.Thread(target=_open_when_ready, args=(url,), daemon=True).start()
        print(f"DropRadar: {url}")
        print("Загружаем данные и модель (10–20 секунд), браузер откроется сам, когда всё будет готово...")
        uvicorn.run("dropradar.api.app:app", host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
