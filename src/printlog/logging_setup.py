"""Logging configuration (spec §1.1 *Logging*).

A later JSON formatter replaces only `configure_logging()`, never logger names
or call sites. Log records carry ids, codes, counts and durations only.
"""

import logging

LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"

_HANDLER_NAME = "printlog-console"

class AccessQueryFilter(logging.Filter):
    """Drop the query string from every uvicorn access line.

    The signed image route's `v`, `exp` and `sig` must never reach a log
    (spec §1.1 *No customer data or credentials in logs*). Matching on the
    path is not enough: a percent-encoded path (`/%61pi/...`) is still routed
    to the image route, so every query string is dropped. uvicorn's access
    record has `args = (client, method, full_path, http_version, status)`;
    the line is kept, only its path is shortened.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) >= 3 and isinstance(args[2], str):
            path = args[2]
            if "?" in path:
                record.args = (*args[:2], path.split("?", 1)[0], *args[3:])
        return True


def configure_logging() -> None:
    """Configure the `printlog` logger at INFO with one stream handler, and
    keep signed image URLs out of uvicorn's access log.

    Idempotent: a second call replaces nothing and adds no handler.
    `propagate` stays `True` so pytest's `caplog` still captures records.
    """
    logger = logging.getLogger("printlog")
    logger.setLevel(logging.INFO)
    if not any(h.get_name() == _HANDLER_NAME for h in logger.handlers):
        handler = logging.StreamHandler()
        handler.set_name(_HANDLER_NAME)
        handler.setFormatter(logging.Formatter(LOG_FORMAT))
        logger.addHandler(handler)
    access = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, AccessQueryFilter) for f in access.filters):
        access.addFilter(AccessQueryFilter())
    # fpdf2's missing-glyph warnings name customer text (spec §1.1 *Missing glyphs*).
    logging.getLogger("fpdf").setLevel(logging.ERROR)
