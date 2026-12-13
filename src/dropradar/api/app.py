"""FastAPI-приложение: API для интерфейса аналитика и раздача собранного фронтенда."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from dropradar import __version__
from dropradar.api.engine import Engine
from dropradar.config import path


@asynccontextmanager
async def lifespan(_app):
    engine()  # данные и модель поднимаются при старте, чтобы первый запрос был быстрым
    yield


app = FastAPI(title="DropRadar", version=__version__, lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["*"], allow_headers=["*"])
app.add_middleware(GZipMiddleware, minimum_size=2000)

_engine: Engine | None = None


def engine() -> Engine:
    """Ленивая загрузка: данные и модель поднимаются при первом запросе."""
    global _engine
    if _engine is None:
        _engine = Engine()
    return _engine


class InjectRequest(BaseModel):
    pattern: str


@app.get("/api/stats")
def stats():
    return engine().stats()


@app.get("/api/graph")
def graph():
    return engine().graph()


@app.get("/api/accounts/{aid}")
def account(aid: str):
    res = engine().account(aid)
    if res is None:
        raise HTTPException(404, "Счёт не найден")
    return res


@app.get("/api/networks")
def networks():
    return engine().networks_list()


@app.get("/api/networks/{nid}")
def network(nid: int):
    res = engine().network(nid)
    if res is None:
        raise HTTPException(404, "Сеть не найдена")
    return res


@app.get("/api/example")
def example():
    res = engine().example()
    if res is None:
        raise HTTPException(404, "Сетей не найдено")
    return res


@app.get("/api/top")
def top(limit: int = 30):
    return engine().top(limit)


@app.get("/api/search")
def search(q: str = ""):
    return engine().search(q)


@app.get("/api/metrics")
def metrics():
    return engine().metrics()


@app.get("/api/patterns")
def patterns():
    return engine().patterns()


@app.post("/api/scenario/inject")
def inject(req: InjectRequest):
    try:
        return engine().inject(req.pattern)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@app.post("/api/scenario/reset")
def reset():
    engine().reset()
    return engine().stats()


# ---------------------------------------------------------------- фронтенд
_static = path("static_dir")
if (_static / "index.html").exists():
    app.mount("/assets", StaticFiles(directory=_static / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        f = _static / full_path
        if full_path and f.is_file():
            return FileResponse(f)
        return FileResponse(_static / "index.html")
else:
    @app.get("/", include_in_schema=False)
    def no_frontend():
        return HTMLResponse("<h2>DropRadar API работает</h2><p>Фронтенд не собран: "
                            "выполните <code>npm run build</code> в папке frontend.</p>"
                            "<p><a href='/docs'>Документация API</a></p>")
