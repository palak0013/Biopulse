from pathlib import Path
from fastapi import Depends, FastAPI
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import engine, get_db
from app.models import Base
from app.routers import analytics,auth, links, redirect, users

Base.metadata.create_all(bind=engine)

app = FastAPI(title="BioPulse API", version="0.1.0")

STATIC_DIR = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

app.include_router(users.router)
app.include_router(links.router)
app.include_router(redirect.router)
app.include_router(analytics.router)
app.include_router(auth.router)

@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse(url="/dashboard")


@app.get("/health")
def health_check(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "connected"}


@app.get("/dashboard", include_in_schema=False)
def serve_dashboard():
    return FileResponse(STATIC_DIR / "dashboard.html")


@app.get("/@{handle}", include_in_schema=False)
def serve_public_bio(handle: str):
    return FileResponse(STATIC_DIR / "bio.html")

