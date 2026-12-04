"""Logging configuration (spec §1.1 *Logging*).

A later JSON formatter replaces only `configure_logging()`, never logger names
or call sites. Log records carry ids, codes, counts and durations only.
"""

import logging

LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"

_HANDLER_NAME = "printlog-console"


def configure_logging() -> None:
    """Configure the `printlog` logger at INFO with one stream handler.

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
    # fpdf2's missing-glyph warnings name customer text (spec §1.1 *Missing glyphs*).
    logging.getLogger("fpdf").setLevel(logging.ERROR)
