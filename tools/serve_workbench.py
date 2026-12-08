"""Launch this checkout and open its page only after the server binds successfully."""
import argparse
import sys
import webbrowser
from pathlib import Path

import uvicorn

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


class WorkbenchServer(uvicorn.Server):
    async def startup(self, sockets=None):
        await super().startup(sockets=sockets)
        if self.started and self.open_browser:
            webbrowser.open(f'http://127.0.0.1:{self.config.port}/xps')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8000)
    parser.add_argument('--open-browser', choices=('True', 'False'), default='False')
    args = parser.parse_args()
    config = uvicorn.Config(
        'app.main:app', host='127.0.0.1', port=args.port,
        headers=[('Cache-Control', 'no-cache')],
    )
    server = WorkbenchServer(config)
    server.open_browser = args.open_browser == 'True'
    server.run()


if __name__ == '__main__':
    main()
