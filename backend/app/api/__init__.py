"""Router FastAPI REST dan WebSocket dashboard live."""

from app.api.routes import router as api_router
from app.api.ws import build_live_snapshot, router as ws_router

__all__ = ["api_router", "build_live_snapshot", "ws_router"]
