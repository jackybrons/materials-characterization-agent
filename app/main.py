"""XPS peak-fitting application entry point."""
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from .xps_api import router as xps_router, page_router as xps_page_router

ROOT = Path(__file__).resolve().parents[1]
app = FastAPI(title='XPS 自动分峰工作台')
app.include_router(xps_router)
from .xps.rounds import router as rounds_router
app.include_router(rounds_router)
from .xps.workbench import router as workbench_router
app.include_router(workbench_router)
from .xps.assistant import router as assistant_router
app.include_router(assistant_router)
from .xps.survey import router as survey_router
app.include_router(survey_router)
app.include_router(xps_page_router)
app.mount('/static', StaticFiles(directory=ROOT / 'static'), name='static')
