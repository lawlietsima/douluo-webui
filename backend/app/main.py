from __future__ import annotations

import logging
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .file_guard import ArchiveConflictError, ForbiddenPathError, secret_log_filter
from .routers import chat, inventory, media_tts, settings, slots, state

# Attach secret redaction filter to root & uvicorn loggers
for logger_name in ("", "uvicorn", "uvicorn.error", "uvicorn.access", "app"):
    logging.getLogger(logger_name).addFilter(secret_log_filter)

app = FastAPI(title="《斗罗世界》本地跑团 WebUI", version="1.0.0")

# Allow Vite dev server on localhost
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5173",
        "http://localhost:5173",
        "http://127.0.0.1:8765",
        "http://localhost:8765",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(ForbiddenPathError)
async def handle_forbidden(_request: Request, exc: ForbiddenPathError):
    return JSONResponse(status_code=403, content={"detail": str(exc)})


@app.exception_handler(ArchiveConflictError)
async def handle_conflict(_request: Request, exc: ArchiveConflictError):
    return JSONResponse(
        status_code=409,
        content={"detail": str(exc), "changed_files": exc.changed_files},
    )


app.include_router(state.router)
app.include_router(chat.router)
app.include_router(slots.router)
app.include_router(inventory.router)
app.include_router(media_tts.router)
app.include_router(settings.router)

# Mount built frontend/dist when available (Section 2.2 single-port local play mode)
FRONTEND_DIST = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if FRONTEND_DIST.exists() and (FRONTEND_DIST / "index.html").exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend-assets")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            return JSONResponse(status_code=404, content={"detail": "Not Found"})
        candidate = (FRONTEND_DIST / full_path).resolve()
        if candidate.is_file() and str(candidate).startswith(str(FRONTEND_DIST.resolve())):
            return FileResponse(candidate)
        return FileResponse(FRONTEND_DIST / "index.html")


def run() -> None:
    # Strictly bind to 127.0.0.1 by default (Section 1.1)
    uvicorn.run("app.main:app", host="127.0.0.1", port=8765, reload=False)


if __name__ == "__main__":
    run()
