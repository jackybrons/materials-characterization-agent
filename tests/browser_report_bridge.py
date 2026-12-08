"""Run the ASGI browser bridge with a deterministic model, without external requests."""
import os
import runpy

from fastapi.testclient import TestClient

from app.xps import assistant
from tests.report_fixtures import report_client

assistant.httpx.Client = report_client({'calls': [], 'transform': None})
os.environ['DEEPSEEK_API_KEY'] = 'browser-report-test-key'
runpy.run_module('tests.browser_bridge', run_name='__main__')
