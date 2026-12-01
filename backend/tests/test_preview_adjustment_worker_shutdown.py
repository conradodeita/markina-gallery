"""Drenagem do consumidor de ajuste, sem banco, fotos ou serviços externos."""

import signal
import threading

import pytest

from app.preview_adjustment import worker


def test_shutdown_finishes_the_current_processing_call_and_admits_no_next_job():
    stop = threading.Event()
    observed = []

    def process(session_factory):
        assert session_factory is worker.SessionLocal
        observed.append("started")
        stop.set()
        observed.append("finished")
        return True

    worker.run_until_stopped(stop_requested=stop, process=process)

    assert observed == ["started", "finished"]


def test_shutdown_before_start_does_not_admit_a_job():
    stop = threading.Event()
    stop.set()

    def unexpected_process(_session_factory):
        pytest.fail("pedido de parada anterior ao ciclo não admite trabalho")

    worker.run_until_stopped(stop_requested=stop, process=unexpected_process)


def test_shutdown_wakes_the_idle_wait_without_waiting_for_the_poll_interval():
    waiting = threading.Event()

    class ObservedStop(threading.Event):
        def wait(self, timeout=None):
            waiting.set()
            return super().wait(timeout)

    stop = ObservedStop()
    calls = []

    def no_work(_session_factory):
        calls.append("poll")
        return False

    consumer = threading.Thread(
        target=worker.run_until_stopped, kwargs={"stop_requested": stop, "process": no_work},
    )
    consumer.start()
    try:
        assert waiting.wait(2), "o consumidor deve alcançar a espera ociosa"
        stop.set()
        consumer.join(1)
        assert not consumer.is_alive(), "SIGTERM não deve aguardar o polling de cinco segundos"
        assert calls == ["poll"]
    finally:
        stop.set()
        consumer.join(2)


def test_transient_processing_failure_preserves_the_next_poll(monkeypatch, caplog):
    stop = threading.Event()
    waits = []
    monkeypatch.setattr(stop, "wait", lambda seconds: waits.append(seconds))
    calls = []

    def process(_session_factory):
        calls.append("attempt")
        if len(calls) == 1:
            raise RuntimeError("synthetic boundary unavailable")
        stop.set()
        return True

    worker.run_until_stopped(stop_requested=stop, process=process)

    assert calls == ["attempt", "attempt"]
    assert waits == [5]
    assert "preview_adjustment.worker_unavailable" in caplog.text
    assert "synthetic boundary unavailable" not in caplog.text


@pytest.mark.parametrize("stop_signal", [signal.SIGTERM, signal.SIGINT])
def test_entrypoint_handles_real_signal_and_finishes_current_call(monkeypatch, stop_signal):
    from app.system_monitor import runtime

    observed = []
    previous = {value: signal.getsignal(value) for value in (signal.SIGTERM, signal.SIGINT)}
    monkeypatch.setattr(runtime, "start_monitor", lambda: None)

    def process(_session_factory):
        observed.append("started")
        signal.raise_signal(stop_signal)
        observed.append("finished")
        return True

    monkeypatch.setattr(worker, "process_one", process)
    try:
        worker.main()
    finally:
        for value, handler in previous.items():
            signal.signal(value, handler)
    assert observed == ["started", "finished"]
