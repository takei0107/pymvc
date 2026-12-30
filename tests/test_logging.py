import io
import logging
import uuid

from pymvc import LoggerBuilder


def _logger_name(test_name: str) -> str:
    return f'tests.{test_name}.{uuid.uuid4().hex}'


def _remove_handler(logger: logging.Logger, handler: logging.Handler):
    logger.removeHandler(handler)
    handler.close()


def test_build_applies_name_level_formatter_and_stream_handler():
    stream = io.StringIO()
    formatter = logging.Formatter('%(levelname)s:%(message)s')
    logger_name = _logger_name('build_configuration')
    logger = (
        LoggerBuilder()
        .name(logger_name)
        .logLevel(logging.WARNING)
        .formatter(formatter)
        .streamHandler(stream)
        .build()
    )
    handler = logger.handlers[-1]

    try:
        assert logger.name == logger_name
        assert logger.level == logging.WARNING
        assert isinstance(handler, logging.StreamHandler)
        assert handler.level == logging.WARNING
        assert handler.formatter is formatter

        logger.info('filtered message')
        logger.warning('visible message')

        assert stream.getvalue() == 'WARNING:visible message\n'
    finally:
        _remove_handler(logger, handler)


def test_stdout_handler_writes_log_to_stdout(capsys):
    logger = (
        LoggerBuilder()
        .name(_logger_name('stdout_handler'))
        .formatter(logging.Formatter('stdout:%(message)s'))
        .stdoutHandler()
        .build()
    )
    handler = logger.handlers[-1]

    try:
        logger.info('stdout message')

        captured = capsys.readouterr()
        assert captured.out == 'stdout:stdout message\n'
        assert captured.err == ''
    finally:
        _remove_handler(logger, handler)


def test_stderr_handler_writes_log_to_stderr(capsys):
    logger = (
        LoggerBuilder()
        .name(_logger_name('stderr_handler'))
        .formatter(logging.Formatter('stderr:%(message)s'))
        .stderrHandler()
        .build()
    )
    handler = logger.handlers[-1]

    try:
        logger.info('stderr message')

        captured = capsys.readouterr()
        assert captured.out == ''
        assert captured.err == 'stderr:stderr message\n'
    finally:
        _remove_handler(logger, handler)
