"""JSON-line ASGI bridge for browser checks without loopback networking."""
import asyncio
import base64
import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient
from app import main, xps_api
from tests.socketless_runner import TestPolicy

asyncio.set_event_loop_policy(TestPolicy())
root = Path(sys.argv[1])
root.mkdir(parents=True, exist_ok=True)
xps_api.DB = root/'xps.sqlite3'
xps_api.IMAGE_DIR = root/'images'
client = TestClient(main.app)
for line in sys.stdin:
    request = json.loads(line)
    try:
        response = client.request(request['method'], request['url'],
                                  headers=request.get('headers'), content=base64.b64decode(request.get('body','')))
        result = {'id':request['id'],'status':response.status_code,'headers':dict(response.headers),
                  'body':base64.b64encode(response.content).decode('ascii')}
    except Exception as exc:
        result = {'id':request['id'],'status':500,'headers':{'content-type':'application/json'},
                  'body':base64.b64encode(json.dumps({'detail':str(exc)}).encode()).decode()}
    print(json.dumps(result),flush=True)
