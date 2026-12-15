from fastapi import APIRouter
from app.models import ReceptionistConfig
from app import store

router = APIRouter(prefix="/api/config", tags=["config"])


@router.get("", response_model=ReceptionistConfig)
def get_config() -> ReceptionistConfig:
    return store.CONFIG


@router.put("", response_model=ReceptionistConfig)
def update_config(updated: ReceptionistConfig) -> ReceptionistConfig:
    store.CONFIG = updated
    return store.CONFIG