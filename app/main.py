from fastapi import Depends, FastAPI
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.routers import links, users, redirect
from app.database import engine, get_db
from app.models import Base

# Create all tables defined in models.py if they do not exist yet
Base.metadata.create_all(bind=engine)

app = FastAPI(title="BioPulse", version="0.1.0")

app.include_router(users.router)
app.include_router(links.router)
app.include_router(redirect.router)


@app.get("/health")
def health_check(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "connected"}
