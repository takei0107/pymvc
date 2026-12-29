import logging
import sys


class LoggerBuilder:
    def __init__(self):
        self.__logger_name = None
        self.__handler = None
        self.__formatter = None
        self.__log_level = logging.INFO

    def name(self, logger_name: str) -> 'LoggerBuilder':
        self.__logger_name = logger_name
        return self

    def streamHandler(self, stream=None) -> 'LoggerBuilder':
        self.__handler = logging.StreamHandler(stream)
        return self

    def stdoutHandler(self) -> 'LoggerBuilder':
        return self.streamHandler(sys.stdout)

    def stderrHandler(self) -> 'LoggerBuilder':
        return self.streamHandler(sys.stderr)

    def formatter(self, formatter: logging.Formatter) -> 'LoggerBuilder':
        self.__formatter = formatter
        return self

    def logLevel(self, log_level: int) -> 'LoggerBuilder':
        self.__log_level = log_level
        return self

    def build(self) -> logging.Logger:
        logger = logging.getLogger(self.__logger_name)
        logger.setLevel(self.__log_level)
        handler = self.__handler
        handler.setLevel(self.__log_level)
        handler.setFormatter(self.__formatter)
        logger.addHandler(handler)
        return logger
