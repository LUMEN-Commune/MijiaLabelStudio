"""Run all BLE operations on one dedicated asyncio/MTA thread."""
from __future__ import annotations

import asyncio
import threading
from concurrent.futures import Future

from PySide6.QtCore import QObject, Signal

from printer_backend import PrinterBackend


class AsyncBridge(QObject):
    result = Signal(str, object)
    error = Signal(str, str)
    state_changed = Signal(dict)
    progress = Signal(int, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._ready = threading.Event()
        self._closing = False
        self._pending: set[Future] = set()
        self._thread = threading.Thread(target=self._run, name="Mijia-BLE", daemon=True)
        self._thread.start()
        if not self._ready.wait(5):
            raise RuntimeError("蓝牙工作线程启动超时，请重新打开程序。")

    def _run(self):
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        self.backend = PrinterBackend(on_status=lambda state: self.state_changed.emit(dict(state)))
        self._ready.set()
        try:
            self.loop.run_forever()
        finally:
            pending = asyncio.all_tasks(self.loop)
            for task in pending:
                task.cancel()
            if pending:
                self.loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
            self.loop.run_until_complete(self.loop.shutdown_asyncgens())
            self.loop.close()

    def submit(self, operation: str, *args):
        if self._closing:
            return

        async def invoke():
            method = getattr(self.backend, operation)
            if operation == "print_raster":
                return await method(*args, on_progress=lambda a, b: self.progress.emit(a, b))
            return await method(*args)

        future = asyncio.run_coroutine_threadsafe(invoke(), self.loop)
        self._pending.add(future)

        def finished(f):
            self._pending.discard(f)
            if self._closing:
                return
            try:
                self.result.emit(operation, f.result())
            except Exception as exc:
                self.error.emit(operation, str(exc) or type(exc).__name__)

        future.add_done_callback(finished)

    def close(self):
        if self._closing:
            return
        self._closing = True
        for future in list(self._pending):
            future.cancel()

        async def shutdown():
            try:
                await asyncio.wait_for(self.backend.disconnect(), timeout=3)
            except Exception:
                pass

        try:
            asyncio.run_coroutine_threadsafe(shutdown(), self.loop).result(timeout=4)
        except Exception:
            pass
        self.loop.call_soon_threadsafe(self.loop.stop)
        self._thread.join(timeout=2)
