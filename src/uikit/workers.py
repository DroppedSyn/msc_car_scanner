"""Run service calls off the UI thread (§15.8)."""

import logging
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Slot

log = logging.getLogger("uikit.workers")


class WorkerSignals(QObject):
    finished = Signal(object)  # result
    failed = Signal(object)  # exception


class Worker(QRunnable):
    """Runs fn(*args, **kwargs) in the thread pool and reports via signals."""

    def __init__(self, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
        super().__init__()
        self.fn, self.args, self.kwargs = fn, args, kwargs
        self.signals = WorkerSignals()
        self.setAutoDelete(False)

    def run(self) -> None:
        """Execute in a pool thread."""
        try:
            result = self.fn(*self.args, **self.kwargs)
        except BaseException as e:
            self.signals.failed.emit(e)
            return
        self.signals.finished.emit(result)


class _Relay(QObject):
    """Lives in the UI thread so callbacks run there (queued connections)."""

    def __init__(
        self,
        on_done: Callable[[Any], None],
        on_error: Callable[[BaseException], None],
        cleanup: Callable[[], None],
    ) -> None:
        super().__init__()
        self._on_done, self._on_error, self._cleanup = on_done, on_error, cleanup

    @Slot(object)
    def done(self, result: Any) -> None:
        self._cleanup()
        self._on_done(result)

    @Slot(object)
    def fail(self, exc: BaseException) -> None:
        self._cleanup()
        self._on_error(exc)


_active: dict[int, tuple[Worker, _Relay]] = {}


def default_error_handler(parent: Any) -> Callable[[BaseException], None]:
    """Show SaverErrors (message + hint) and log anything unexpected."""

    def handle(exc: BaseException) -> None:
        show = getattr(parent, "show_error", None)
        if show is not None:
            show(exc)
        else:
            log.error("background task failed: %r", exc)

    return handle


def run_in_background(
    parent: Any,
    fn: Callable[..., Any],
    *args: Any,
    on_done: Callable[[Any], None],
    on_error: Callable[[BaseException], None] | None = None,
    busy_text: str = "Working…",
    **kwargs: Any,
) -> Worker:
    """Run fn in the pool; call on_done/on_error on the UI thread. Toggles parent busy state."""
    worker = Worker(fn, *args, **kwargs)
    begin = getattr(parent, "begin_busy", None)
    end = getattr(parent, "end_busy", None)
    key = id(worker)

    def cleanup() -> None:
        _active.pop(key, None)
        if end is not None:
            end()

    relay = _Relay(on_done, on_error or default_error_handler(parent), cleanup)
    worker.signals.finished.connect(relay.done)
    worker.signals.failed.connect(relay.fail)
    _active[key] = (worker, relay)
    if begin is not None:
        begin(busy_text)
    QThreadPool.globalInstance().start(worker)
    return worker
