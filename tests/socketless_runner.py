"""Run in-process ASGI tests on hosts that block loopback socket pairs.

This is a test-only event loop. Polling replaces the selector wakeup socket;
network requests and browser checks must still run with the normal loop.
"""
import asyncio
import selectors
import sys
import time

import pytest


class PollingSelector(selectors.SelectSelector):
    def select(self, timeout=None):
        timeout = min(timeout if timeout is not None else .005, .005)
        if not self.get_map():
            time.sleep(timeout)
            return []
        return super().select(timeout)


class SocketlessLoop(asyncio.SelectorEventLoop):
    def __init__(self):
        super().__init__(PollingSelector())

    def _make_self_pipe(self):
        self._ssock = self._csock = None

    def _close_self_pipe(self):
        pass

    def _write_to_self(self):
        pass


class TestPolicy(asyncio.DefaultEventLoopPolicy):
    def new_event_loop(self):
        return SocketlessLoop()


if __name__ == '__main__':
    asyncio.set_event_loop_policy(TestPolicy())
    raise SystemExit(pytest.main(sys.argv[1:]))
