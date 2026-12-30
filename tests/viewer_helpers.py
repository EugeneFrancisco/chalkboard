"""Shared setup for the optional browser checks."""
from contextlib import contextmanager
import threading
import time

from chalkboard.server import ViewerServer
from workspace import FIXTURES

SAMPLE_FILES = FIXTURES / 'demo' / 'sample-files'


@contextmanager
def running_viewer(root, board):
    """Serve a disposable board on an ephemeral port until the check finishes."""
    with ViewerServer(root, board, port=0) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join(timeout=5)


def record_page_errors(page):
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    return errors


def eventually(check, message='Condition was not met', timeout=8):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        value = check()
        if value:
            return value
        time.sleep(.04)
    raise AssertionError(message)
