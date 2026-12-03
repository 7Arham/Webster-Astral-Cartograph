from fastapi import FastAPI
from .routes import router
from .extras import router as extra_router
app = FastAPI(title='RepoPilot', version='2.0.0')
app.include_router(router)
app.include_router(extra_router)
