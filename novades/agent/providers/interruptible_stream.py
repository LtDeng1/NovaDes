"""Keep blocking HTTP reads off the Agent's cancellable command lane."""
from __future__ import annotations

import socket
from queue import Empty, Full, Queue
from threading import Event, Thread


class StreamStop:
    def __init__(self):
        self.event = Event()
        self.response = None

    def is_set(self):
        return self.event.is_set()

    def cancel(self):
        self.event.set()
        # Interrupt an established socket without calling Response.close()
        # concurrently with its buffered reader. The reader owns cleanup.
        raw = getattr(self.response, "raw", None)
        connection = getattr(raw, "connection", None)
        sock = getattr(connection, "sock", None)
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


def interruptible_stream(produce, cancel, slots):
    """Yield items until cancelled. Bound detached connect/header waits."""
    stop = StreamStop()
    pending = Queue(maxsize=64)
    finished = object()

    def send(item):
        while not stop.is_set():
            try:
                pending.put(item, timeout=0.05)
                return
            except Full:
                pass

    def read():
        try:
            for item in produce(stop):
                if stop.is_set():
                    break
                send(item)
        except Exception as error:
            send(error)
        finally:
            slots.release()
            send(finished)

    is_cancelled = getattr(cancel, "is_set", lambda: False)
    while not is_cancelled():
        if slots.acquire(timeout=0.05):
            break
    else:
        return
    try:
        Thread(target=read, name="NovaDes model HTTP", daemon=True).start()
    except RuntimeError:
        slots.release()
        raise
    try:
        while not is_cancelled():
            try:
                item = pending.get(timeout=0.05)
            except Empty:
                continue
            if item is finished:
                return
            if isinstance(item, Exception):
                raise item
            if not is_cancelled():
                yield item
    finally:
        stop.cancel()
