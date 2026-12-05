"""AC-LOG-02, AC-LOG-07; no signed image URL in uvicorn's access log (M3.3b)."""

import logging

import pytest

from printlog import logging_setup


@pytest.fixture
def clean_printlog_logger():
    logger = logging.getLogger("printlog")
    saved = (logger.level, list(logger.handlers), logger.propagate)
    fpdf_level = logging.getLogger("fpdf").level
    access = logging.getLogger("uvicorn.access")
    access_filters = list(access.filters)
    yield logger
    access.filters[:] = access_filters
    logger.setLevel(saved[0])
    logger.handlers[:] = saved[1]
    logger.propagate = saved[2]
    logging.getLogger("fpdf").setLevel(fpdf_level)


def own_handlers(logger):
    return [h for h in logger.handlers if h.get_name() == logging_setup._HANDLER_NAME]


def test_format_and_level(clean_printlog_logger):
    # AC-LOG-02
    logging_setup.configure_logging()
    (handler,) = own_handlers(clean_printlog_logger)
    assert handler.formatter._fmt == "%(asctime)s %(levelname)s %(name)s %(message)s"
    assert clean_printlog_logger.level == logging.INFO
    record = logging.getLogger("printlog.services.storage").makeRecord(
        "printlog.services.storage", logging.INFO, __file__, 1, "job_id=7", None, None
    )
    assert handler.format(record).endswith(" INFO printlog.services.storage job_id=7")


def test_twice_keeps_one_handler_and_caplog_works(clean_printlog_logger, caplog):
    # AC-LOG-07
    logging_setup.configure_logging()
    logging_setup.configure_logging()
    assert len(own_handlers(clean_printlog_logger)) == 1
    assert clean_printlog_logger.level == logging.INFO
    assert clean_printlog_logger.propagate is True
    assert logging.getLogger("fpdf").level == logging.ERROR

    logging.getLogger("printlog.services.storage").warning("image_missing job_id=3")
    assert [(r.name, r.levelno) for r in caplog.records] == [
        ("printlog.services.storage", logging.WARNING)
    ]


SIGNED_PATH = (
    "/api/v1/jobs/7/image?v=0b7e9d1c-4c55-4c0a-9a43-3f6f0b1a2c3d"
    "&exp=1764806400&sig=" + "ab" * 32
)


def access_record(path: str) -> logging.LogRecord:
    """A record shaped like uvicorn's access line (`h11_impl` / `httptools_impl`)."""
    return logging.getLogger("uvicorn.access").makeRecord(
        "uvicorn.access", logging.INFO, __file__, 1,
        '%s - "%s %s HTTP/%s" %d', ("127.0.0.1:50000", "GET", path, "1.1", 200), None,
    )


def test_access_log_drops_the_image_query_string(clean_printlog_logger, caplog):
    logging_setup.configure_logging()
    caplog.set_level(logging.INFO, logger="uvicorn.access")
    access = logging.getLogger("uvicorn.access")
    access.handle(access_record(SIGNED_PATH))
    # A percent-encoded prefix is still routed to the image route (QA on #52)
    access.handle(access_record(SIGNED_PATH.replace("/api/", "/%61pi/", 1)))
    access.handle(access_record("/catalogs"))
    messages = [r.getMessage() for r in caplog.records if r.name == "uvicorn.access"]
    assert messages == [
        '127.0.0.1:50000 - "GET /api/v1/jobs/7/image HTTP/1.1" 200',
        '127.0.0.1:50000 - "GET /%61pi/v1/jobs/7/image HTTP/1.1" 200',
        '127.0.0.1:50000 - "GET /catalogs HTTP/1.1" 200',
    ]
    for message in messages:
        assert "sig=" not in message and "exp=" not in message


def test_access_filter_added_once(clean_printlog_logger):
    logging_setup.configure_logging()
    logging_setup.configure_logging()
    filters = logging.getLogger("uvicorn.access").filters
    assert sum(isinstance(f, logging_setup.AccessQueryFilter) for f in filters) == 1
