import logging
import sys
from email.message import Message
from urllib.parse import urlsplit
from urllib.request import Request


class HTTPException(Exception):
    def __init__(self, code: int, phrase: str, detail: str):
        self.__code = code
        self.__phrase = phrase
        self.__detail = detail
        super().__init__(f'HTTPException: {code=}, {phrase=}, {detail=}')

    @property
    def code(self) -> int:
        return self.__code

    @property
    def phrase(self) -> str:
        return self.__phrase

    @property
    def detail(self) -> str:
        return self.__detail


class NotFoundException(HTTPException):
    def __init__(self, detail: str):
        super().__init__(404, 'Not Found', detail)


class InternalServerErrorException(HTTPException):
    def __init__(self, detail: str):
        super().__init__(500, 'Internal Server Error', detail)


class MethodDispatcher:
    def __init__(self, instance: any):
        self.__instance = instance

    def distpach(self, method_name: str) -> any:
        method = getattr(self.__instance, method_name)
        return method()


class HTTPRequest(Request):
    def __init__(
        self,
        url: str,
        data=None,
        headers: dict | None = None,
        origin_req_host: str | None = None,
        unverifiable: bool = False,
        method: str | None = None,
        client_address: tuple[str, int] | None = None,
    ):
        super().__init__(
            url,
            data,
            headers if headers is not None else {},
            origin_req_host,
            unverifiable,
            method,
        )
        self.__parse_url()
        self.__client_host = (
            client_address[0] if client_address is not None else None
        )
        self.__client_port = (
            client_address[1] if client_address is not None else None
        )

    def __parse_url(self):
        result = urlsplit(self.get_full_url())
        self.__path = result.path
        self.__scheme = result.scheme
        self.__query_raw = result.query
        self.__fragment_part = result.fragment

    @property
    def path(self) -> str:
        return self.__path

    @property
    def scheme(self) -> str:
        return self.__scheme

    @property
    def query_raw(self) -> str:
        return self.__query_raw

    @property
    def fragment_part(self) -> str:
        return self.__fragment_part

    @property
    def client_host(self) -> str | None:
        return self.__client_host

    @property
    def client_port(self) -> int | None:
        return self.__client_port


class PyMVCHTTPRequest(HTTPRequest):
    def __init__(
        self,
        url: str,
        data=None,
        headers: dict | None = None,
        origin_req_host=None,
        unverifiable=False,
        method=None,
        client_address: tuple[str, int] | None = None,
    ):
        super().__init__(
            url,
            data,
            headers if headers is not None else {},
            origin_req_host,
            unverifiable,
            method,
            client_address,
        )


class PyMVCHTTPResponse:
    def __init__(
        self, code: int, phrase: str, data=None, headers: dict | None = None
    ):
        self.__code = code
        self.__phrase = phrase
        self.__data = data
        self.__headers = Message()

        for name, value in headers.items():
            self.__headers.add_header(name, value)

    def add_header(self, name, value, **params):
        self.__headers.add_header(name, value, **params)

    @property
    def code(self) -> int:
        return self.__code

    @property
    def phrase(self) -> str:
        return self.__phrase

    @property
    def headers(self) -> Message:
        return self.__headers

    @property
    def data(self) -> any:
        return self.__data


class RouteNotExistException(Exception):
    def __init__(self, http_method: str, path: str):
        super().__init__(f"route of {http_method}:{path} doesn't exist")


class Router:
    def __init__(self):
        self.__routes: dict[str, dict[str, tuple[object, str]]] = {
            'GET': {},
            'POST': {},
            'PUT': {},
            'DELETE': {},
        }

    def register(self, http_method: str, path: str, route: tuple[object, str]):
        table = self.__routes[http_method]
        table[path] = route

    def resolve(self, req: PyMVCHTTPRequest) -> tuple[object, str]:
        http_method = req.get_method()
        path = req.path

        table = self.__routes.get(http_method)
        if table is None:
            raise RouteNotExistException(http_method, path)

        tpl = table.get(path)
        if tpl is None:
            raise RouteNotExistException(http_method, path)

        return tpl


class PyMVCHTTPRequestHandler:
    def __init__(self, router: Router):
        self.__router = router

    def handleRequest(self, req: PyMVCHTTPRequest) -> PyMVCHTTPResponse:
        try:
            controller_cls, method_name = self.__router.resolve(req)

            controller = controller_cls()
            dispatcher = MethodDispatcher(controller)

            view = dispatcher.distpach(method_name)
            html = view.render()
            response_body = html.encode('utf-8')
            content_length = len(response_body)

            return PyMVCHTTPResponse(
                200,
                'OK',
                response_body,
                {'Content-Length': f'{content_length}'},
            )
        except RouteNotExistException as e:
            raise NotFoundException(str(e)) from e
        except Exception as e:
            raise InternalServerErrorException(str(e)) from e


class View:
    def __init__(self, renderer: callable, data: [dict[str, any]]):
        self.__renderer = renderer
        self.__data = data

    def render(self) -> str:
        return self.__renderer(**self.__data)


def get(path: str = ''):
    def decorator(func):
        func._route = {'path': path, 'http_method': 'GET'}
        return func

    return decorator


def controller(base_path: str = ''):
    def decorator(cls):
        routes = {}
        for name, attr in vars(cls).items():
            if hasattr(attr, '_route'):
                route = attr._route
                http_method = route['http_method']

                table = routes.setdefault(http_method, {})
                table[base_path + route['path']] = (cls, name)

        cls._routes = routes
        return cls

    return decorator


class Module:
    def imports(self) -> list['Module']:
        return []

    def controllers(self) -> list[object]:
        return []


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


class PyMVCApplication:
    def __init__(self, module: Module, *, fw_loglevel: int = logging.INFO):
        self.__module = module
        self.__router = Router()
        self.__init_router()
        self.__request_handler = PyMVCHTTPRequestHandler(self.__router)
        self.__init_logger(fw_loglevel)

    def run(self):
        pass

    def __init_router(self):
        for controller_cls in self.__module.controllers():
            routes = controller_cls._routes
            for http_method, route in routes.items():
                for path, tpl in route.items():
                    self.__router.register(http_method, path, tpl)

    def __create_app_log_formatter(self) -> logging.Formatter:
        return logging.Formatter(
            fmt='%(asctime)s %(levelname)s [%(filename)s:%(lineno)d] %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S',
        )

    def __init_logger(self, loglevel: int):
        self.__logger = (
            LoggerBuilder()
            .name(self.__class__.__name__)
            .logLevel(loglevel)
            .stdoutHandler()
            .formatter(self.__create_app_log_formatter())
            .build()
        )

    @property
    def request_handler(self) -> PyMVCHTTPRequestHandler:
        return self.__request_handler

    @property
    def logger(self) -> logging.Logger:
        return self.__logger


if __name__ == '__main__':
    pass
