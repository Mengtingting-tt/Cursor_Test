from fastapi import APIRouter

from backend.app.schemas import SchemaResponse
from backend.app.services.schema_service import get_database_schema

router = APIRouter(prefix="/schema", tags=["schema"])


@router.get("", response_model=SchemaResponse)
def get_schema() -> SchemaResponse:
    return get_database_schema()
