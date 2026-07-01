from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.api.chat import router as chat_router
from backend.app.api.health import router as health_router
from backend.app.api.schema import router as schema_router
from backend.app.api.sessions import router as sessions_router
from backend.app.core.config import get_settings
from backend.app.core.database import init_database

settings = get_settings()
app = FastAPI(title=settings.app_name, version=settings.app_version)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router, prefix=settings.api_prefix)
app.include_router(sessions_router, prefix=settings.api_prefix)
app.include_router(schema_router, prefix=settings.api_prefix)
app.include_router(chat_router, prefix=settings.api_prefix)


@app.on_event("startup")
def on_startup() -> None:
    init_database()


@app.get("/")
def root() -> dict[str, str]:
    return {"message": "Intelligent Data Analysis System backend is running."}
