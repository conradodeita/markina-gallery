"""Worker exclusivo, sem portas e sem dependência do ciclo HTTP ou da fila facial."""

import logging
import signal
import threading

from app.auth import SessionLocal
from app.preview_adjustment.service import process_one

logger = logging.getLogger(__name__)
_STOP_REQUESTED = threading.Event()


def run_until_stopped(*, stop_requested=None, process=None) -> None:
    stop_requested = stop_requested if stop_requested is not None else _STOP_REQUESTED
    process = process if process is not None else process_one
    while not stop_requested.is_set():
        try:
            worked = process(SessionLocal)
        except Exception:  # noqa: BLE001 -- Recuperação do loop após falha de infraestrutura.
            logger.warning("preview_adjustment.worker_unavailable")
            worked = False
        if not worked:
            stop_requested.wait(5)


def _request_stop(_signum, _frame) -> None:
    """Conclui o process_one atual antes de encerrar o consumidor."""

    _STOP_REQUESTED.set()


def main():
    from app.system_monitor.runtime import start_monitor

    _STOP_REQUESTED.clear()
    signal.signal(signal.SIGTERM, _request_stop)
    signal.signal(signal.SIGINT, _request_stop)
    start_monitor()
    logging.basicConfig(level=logging.INFO)
    logger.info("preview_adjustment.worker_ready")
    run_until_stopped()
    logger.info("preview_adjustment.worker_stopped")


if __name__ == "__main__":
    main()
