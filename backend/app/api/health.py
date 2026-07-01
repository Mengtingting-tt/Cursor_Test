from fastapi import APIRouter

from backend.app.core.config import get_settings
from backend.app.core.database import get_connection
from backend.app.schemas import HealthCheckDetails, HealthResponse

router = APIRouter(prefix="/health", tags=["health"])


@router.get("", response_model=HealthResponse)
def health_check() -> HealthResponse:
    settings = get_settings()
    return HealthResponse(
        status="ok",
        app_name=settings.app_name,
        version=settings.app_version,
    )


@router.get("/details", response_model=HealthCheckDetails)
def health_details() -> HealthCheckDetails:
    connection = get_connection()
    cursor = connection.execute("SELECT value FROM app_meta WHERE key = 'database_status'")
    row = cursor.fetchone()
    database_status = row[0] if row else "unknown"
    settings = get_settings()
    return HealthCheckDetails(database=database_status, version=settings.app_version)
