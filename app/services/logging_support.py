from __future__ import annotations

import logging
from typing import Callable


def configure_logging(level: int = logging.INFO) -> logging.Logger:
    logger = logging.getLogger("engelinc_documentos")
    logger.setLevel(level)
    if not logger.handlers:
        stream_handler = logging.StreamHandler()
        stream_handler.setFormatter(
            logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")
        )
        logger.addHandler(stream_handler)
    return logger


class CallbackLogHandler(logging.Handler):
    def __init__(self, callback: Callable[[str], None]) -> None:
        super().__init__()
        self._callback = callback

    def emit(self, record: logging.LogRecord) -> None:
        msg = self.format(record)
        self._callback(msg)
