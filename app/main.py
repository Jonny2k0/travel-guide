"""FastAPI-Anwendung für den Reiseführer."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.dependencies import get_storage
from app.api.routes import router

_FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: .env laden, Data-Verzeichnisse sicherstellen."""
    # .env laden falls vorhanden (für ANTHROPIC_API_KEY)
    env_file = Path(__file__).resolve().parent.parent / ".env"
    if env_file.exists():
        from dotenv import load_dotenv
        load_dotenv(env_file)

    storage = get_storage()
    await storage.ensure_dirs()
    yield


app = FastAPI(
    title="Reiseführer",
    description="KI-gestützter Reiseplaner für mehrtägige Trekking-Reisen in Europa",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router, prefix="/api/v1")


# --- Frontend ---
if _FRONTEND_DIR.exists():
    @app.get("/")
    async def serve_index():
        return FileResponse(_FRONTEND_DIR / "index.html")

    app.mount("/static", StaticFiles(directory=_FRONTEND_DIR), name="frontend")


def main() -> None:
    """Entry-Point für ``reisefuehrer`` CLI-Befehl."""
    import uvicorn

    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=True)


if __name__ == "__main__":
    main()
