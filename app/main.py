from fastapi import FastAPI, HTTPException
from app.config import get_settings
from app.db import database_ready

settings = get_settings()
app = FastAPI(title="HemoFlow Network", version=settings.app_version)

@app.get("/health", tags=["system"])
def health() -> dict[str, str]:
    try:
        database_ready()
    except Exception as exc:
        raise HTTPException(status_code=503, detail="database unavailable") from exc
    return {"status": "ok", "service": "hemoflow-network", "version": settings.app_version}

