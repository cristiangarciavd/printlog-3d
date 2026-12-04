"""AC-LOG-02, AC-LOG-07."""

import logging

import pytest

from printlog import logging_setup


@pytest.fixture
def clean_printlog_logger():
    logger = logging.getLogger("printlog")
    saved = (logger.level, list(logger.handlers), logger.propagate)
    fpdf_level = logging.getLogger("fpdf").level
    yield logger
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
