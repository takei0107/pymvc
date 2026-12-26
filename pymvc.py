import enum
import http
import io
import logging
import shutil
import sys
import typing
from email.message import Message
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request


class Utils:
    @classmethod
    def read_into_bytearray(
        cls, data: io.BufferedIOBase, length: int
    ) -> bytearray:
        buffer = bytearray(length)
        data.readinto(buffer)
        return buffer


class HTTPStatusKey(enum.IntEnum):
    KEY_200_OK = 200
    KEY_400_BAD_REQUEST = 400
    KEY_404_NOT_FOUND = 404
    KEY_405_METHOD_NOT_ALLOWED = 405
    KEY_500_INTERNAL_SERVER_ERROR = 500


class HTTPStatus:
    __dic: typing.ClassVar[dict[HTTPStatusKey, tuple[enum.IntEnum, str]]] = {
        HTTPStatusKey.KEY_200_OK: (http.HTTPStatus.OK, 'OK'),
        HTTPStatusKey.KEY_400_BAD_REQUEST: (
            http.HTTPStatus.BAD_REQUEST,
            'Bad Request',
        ),
        HTTPStatusKey.KEY_404_NOT_FOUND: (
            http.HTTPStatus.NOT_FOUND,
            'Not Found',
        ),
        HTTPStatusKey.KEY_405_METHOD_NOT_ALLOWED: (
            http.HTTPStatus.METHOD_NOT_ALLOWED,
            'Method Not Allowed',
        ),
        HTTPStatusKey.KEY_500_INTERNAL_SERVER_ERROR: (
            http.HTTPStatus.INTERNAL_SERVER_ERROR,
            'Internal Server Error',
        ),
    }

    @classmethod
    def get(cls, key: HTTPStatusKey) -> tuple[enum.IntEnum, str]:
        return cls.__dic[key]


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


class BadRequestException(HTTPException):
    def __init__(self, detail: str):
        super().__init__(
            *HTTPStatus.get(HTTPStatusKey.KEY_400_BAD_REQUEST), detail
        )


class NotFoundException(HTTPException):
    def __init__(self, detail: str):
        super().__init__(
            *HTTPStatus.get(HTTPStatusKey.KEY_404_NOT_FOUND), detail
        )


class MethodNotAllowedException(HTTPException):
    def __init__(self, detail: str):
        super().__init__(
            *HTTPStatus.get(HTTPStatusKey.KEY_405_METHOD_NOT_ALLOWED), detail
        )


class InternalServerErrorException(HTTPException):
    def __init__(self, detail: str):
        super().__init__(
            *HTTPStatus.get(HTTPStatusKey.KEY_500_INTERNAL_SERVER_ERROR), detail
        )


class PyMVCHTTPDataType(enum.IntEnum):
    BYTES = enum.auto()
    FILELIKE = enum.auto()
    BYTESLIKE = enum.auto()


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
        try:
            self.__queries = parse_qs(self.__query_raw, strict_parsing=True)
        except ValueError as e:
            raise BadRequestException('urllib.parse_qs() failed') from e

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
    def queries(self) -> dict[str, list[str]]:
        return self.__queries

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
        data_type: PyMVCHTTPDataType | None = None,
        data=None,
        headers: dict | None = None,
        origin_req_host=None,
        unverifiable=False,
        method=None,
        client_address: tuple[str, int] | None = None,
        content_length: int | None = None,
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
        self.__data_type = data_type
        self.__content_length = content_length
        self.__forms: dict[str, list[str]] = None
        self.__parse_body()

    def __parse_body(self):
        if (
            self.data is None
            or self.__data_type is None
            or self.__content_length is None
        ):
            return

        if self.headers['Content-Type'] == 'application/x-www-form-urlencoded':
            self.__parse_form_urlencoded_data()
        elif self.headers['Content-Type'].startswith('multipart/form-data;'):
            self.__parse_multipart_form_data()

    def __parse_form_urlencoded_data(self):
        match self.__data_type:
            case PyMVCHTTPDataType.BYTES | PyMVCHTTPDataType.BYTESLIKE:
                self.__forms = parse_qs(self.data.decode('utf-8'))
            case PyMVCHTTPDataType.FILELIKE:
                buf_reader = (
                    self.data
                    if isinstance(self.data, io.BufferedIOBase)
                    else io.BufferedReader(self.data)
                )
                bytearray = Utils.read_into_bytearray(
                    buf_reader, self.__content_length
                )
                self.__forms = parse_qs(bytearray.decode('utf-8'))
            case _:
                raise TypeError('unexpected RequestDataType')

    def __parse_multipart_form_data(self):
        raise NotImplementedError('must override in subclass')


class PyMVCHTTPResponse:
    def __init__(
        self,
        code: int,
        phrase: str,
        headers: dict | None = None,
        data_reader=None,
    ):
        self.__code = code
        self.__phrase = phrase
        self.__headers = Message()
        self.__data_reader = data_reader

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

    def copyData(self, fdst: io.RawIOBase, io_buffer_size: int = 8192):
        shutil.copyfileobj(self.__data_reader, fdst, io_buffer_size)

    def generateChunks(self, chunk_size: int = 8192):
        while chunk := self.__data_reader.read(chunk_size):
            yield chunk


class RouteNotExistException(Exception):
    def __init__(self, http_method: str, path: str):
        super().__init__(f"route of {http_method}:{path} doesn't exist")


class Router:
    def __init__(self):
        self.__routes_by_http_method: dict[
            http.HTTPMethod, dict[str, tuple[type, str]]
        ] = {
            http.HTTPMethod.GET: {},
            http.HTTPMethod.HEAD: {},
            http.HTTPMethod.POST: {},
            http.HTTPMethod.PUT: {},
            http.HTTPMethod.DELETE: {},
        }

    def register(
        self, http_method: http.HTTPMethod, path: str, route: tuple[type, str]
    ):
        routes = self.__routes_by_http_method[http_method]
        routes[path] = route

        if http_method == http.HTTPMethod.GET:
            self.__routes_by_http_method[http.HTTPMethod.HEAD][path] = route

    def resolve(self, req: PyMVCHTTPRequest) -> tuple[type, str]:
        http_method = req.get_method()
        path = req.path

        try:
            routes = self.__routes_by_http_method[http_method]
        except KeyError as e:
            raise MethodNotAllowedException(str(e)) from e

        route = routes.get(path)
        if route is None:
            raise RouteNotExistException(http_method, path)

        return route


class ActionResult:
    def toReader(self) -> (io.RawIOBase, int):
        raise NotImplementedError('must override in subclass')


class View(ActionResult):
    def __init__(self, renderer: callable, data: [dict[str, any]]):
        self.__renderer = renderer
        self.__data = data
        self.__content_length = -1

    def __render(self) -> str:
        return self.__renderer(**self.__data)

    def __renderToBytes(self, encoding: str = 'utf-8') -> bytes:
        text = self.__render()
        return text.encode(encoding)

    def toReader(self) -> (io.RawIOBase, int):
        _bytes = self.__renderToBytes('utf-8')
        return io.BytesIO(_bytes), len(_bytes)


class File(ActionResult):
    def __init__(self, src_stream: io.RawIOBase, length: int):
        self.__src_stream = src_stream
        self.__length = length

    def toReader(self) -> (io.RawIOBase, int):
        return self.__src_stream, self.__length


class Dispatcher:
    def __init__(self, clazz: type, *args: any, **kwargs: any):
        self.__instance = clazz(*args, **kwargs)

    def distpachMethod(
        self, method_name: str, *args: any, **kwargs: any
    ) -> ActionResult:
        method = getattr(self.__instance, method_name)
        return method(*args, **kwargs)


class Middleware:
    class Chain:
        class Unit:
            def __init__(self, middleware=None):
                self.__middleware = middleware
                self.__next = None

            @property
            def next(self):
                return self.__next

            @property
            def value(self):
                return self.__middleware

        def __init__(self):
            self.__root: Middleware.Chain.Unit = Middleware.Chain.Unit()

        def append(self, middleware):
            p: Middleware.Chain.Unit = self.__root
            while p.next is not None:
                p = p.next
            p.next = Middleware.Chain.Unit(middleware)

        def sequence(
            self,
            req: PyMVCHTTPRequest,
            finish: typing.Callable[[PyMVCHTTPRequest], PyMVCHTTPResponse],
        ) -> PyMVCHTTPResponse:
            def recursive(
                unit: Middleware.Chain.Unit, req: PyMVCHTTPRequest
            ) -> PyMVCHTTPResponse:
                if unit is None:
                    return finish(req)
                else:

                    def next() -> PyMVCHTTPResponse:
                        return recursive(unit.next, req)

                    middleware = unit.value
                    return middleware.apply(req, next)

            return recursive(self.__root.next, req)

    def apply(
        req: PyMVCHTTPRequest, next: typing.Callable[[None], PyMVCHTTPResponse]
    ) -> PyMVCHTTPResponse:
        """
        ... request handling
        res = next() #
        ... response handling
        return res
        """


class PyMVCHTTPRequestHandler:
    def __init__(self, router: Router, middleware_chain: Middleware.Chain):
        self.__router = router
        self.__middleware_chain = middleware_chain

    def handleRequest(self, req: PyMVCHTTPRequest) -> PyMVCHTTPResponse:
        def handler(req: PyMVCHTTPRequest) -> PyMVCHTTPResponse:
            headers = {}

            reader = None
            if req.get_method() != http.HTTPMethod.HEAD:
                result = self.__dispatch_action(req)
                reader, content_length = result.toReader()
                headers['Content-Length'] = str(content_length)

            return PyMVCHTTPResponse(
                *HTTPStatus.get(HTTPStatusKey.KEY_200_OK), headers, reader
            )

        try:
            return self.__middleware_chain.sequence(req, handler)
        except RouteNotExistException as e:
            raise NotFoundException(str(e)) from e
        except HTTPException:
            raise
        except Exception as e:
            raise InternalServerErrorException(str(e)) from e

    def __dispatch_action(self, req: PyMVCHTTPRequest) -> ActionResult:
        controller_cls, method_name = self.__router.resolve(req)
        dispatcher = Dispatcher(controller_cls)
        return dispatcher.distpachMethod(method_name)

    def __render_view(self, view: View) -> str:
        return view.render()

    def __create_response_body(self, view: View) -> (bytes, int):
        data = view.renderToBytes()
        return (data, len(data))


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


class PyMVCApplicationException(Exception):
    def __init__(self, detail: str):
        super().__init__(
            f'PyMVCApplication exception occures. detail:\n\tf{detail}'
        )


def get(path: str = ''):
    def decorator(func):
        func._route: dict[str, http.HTTPMethod] = {
            'path': path,
            'http_method': http.HTTPMethod.GET,
        }
        return func

    return decorator


CONTROLLABLE_HTTP_METHOD = [
    http.HTTPMethod.GET,
    http.HTTPMethod.HEAD,
    http.HTTPMethod.POST,
    http.HTTPMethod.PUT,
    http.HTTPMethod.DELETE,
]


class NotControllableHTTPMethodExcption(PyMVCApplicationException):
    def __init__(self, http_method: str):
        super().__init__(f'HTTP Method:{http_method} is not controllable')


def controller(base_path: str = ''):
    def controllable(http_method: str) -> bool:
        return http_method in CONTROLLABLE_HTTP_METHOD

    def decorator(cls):
        def get_routes() -> dict:
            routes = {}
            for method_name, attr in vars(cls).items():
                if hasattr(attr, '_route'):
                    route = attr._route
                    http_method = route['http_method']

                    if not controllable(http_method):
                        raise NotControllableHTTPMethodExcption(http_method)

                    table = routes.setdefault(http_method, {})
                    table[base_path + route['path']] = (cls, method_name)
            return routes

        cls._get_routes = get_routes
        return cls

    return decorator


class Module:
    class InvalidControllerStatusException(PyMVCApplicationException):
        def __init__(self, detail: str):
            super().__init__(detail)

    def imports(self) -> list['Module']:
        """return list of Module instance"""
        return []

    def controllers(self) -> list[type]:
        """return list of Controller class (not instance)"""
        return []


class ModuleTree:
    class DetectDuplicationModuleException(PyMVCApplicationException):
        def __init__(self, module_name: str):
            super().__init__(f'detect duplication. Module:{module_name}')

    class Node:
        def __init__(self, module: Module):
            self.__module: Module = module
            self.__children: list[ModuleTree.Node] = []

        def build(self, memo: set[type]):
            for module in self.__module.imports():
                if self.__detect_duplication(module, memo):
                    raise ModuleTree.DetectDuplicationModuleException(
                        module.__class__.__name__
                    )
                memo.add(type(module))
                child_node = ModuleTree.Node(module)
                child_node.build(memo)
                self.__children.append(child_node)

        def __detect_duplication(self, module: Module, memo: set[type]) -> bool:
            return type(module) in memo

        def consumeChildren(self, consumer: typing.Callable[[Module], None]):
            for child_node in self.__children:
                child_node.consumeChildren(consumer)
            consumer(self.__module)

    def __init__(self, top_module: Module):
        self.__root: ModuleTree.Node = ModuleTree.Node(top_module)
        self.__memo: set[type] = set()

    def build(self):
        self.__root.build(self.__memo)

    def consumeNodes(self, consumer: typing.Callable[[Module], None]):
        self.__root.consumeChildren(consumer)


class PyMVCApplication:
    class InitializeException(PyMVCApplicationException):
        def __init__(self):
            super().__init__('initialize PyMVCApplication failed')

    def __init__(self, module: Module, *, fw_loglevel: int = logging.INFO):
        try:
            self.__module: Module = module
            self.__module_tree: ModuleTree = ModuleTree(self.__module)
            self.__module_tree.build()
            self.__router: Router = Router()
            self.__init_router()
            self.__middleware_chain = Middleware.Chain()
            self.__request_handler: PyMVCHTTPRequestHandler = (
                PyMVCHTTPRequestHandler(self.__router, self.__middleware_chain)
            )
            self.__init_logger(fw_loglevel)
        except Exception as e:
            raise PyMVCApplication.InitializeException() from e

    def __init_router(self):
        def consumer(module: Module):
            for controller_cls in module.controllers():
                if not hasattr(controller_cls, '_get_routes'):
                    raise Module.InvalidControllerStatusException(
                        f"Controller class doesn't decorated @controller. class={controller_cls.__name__}"
                    )
                routes = controller_cls._get_routes()
                for http_method, route in routes.items():
                    for path, tpl in route.items():
                        self.__router.register(http_method, path, tpl)

        self.__module_tree.consumeNodes(consumer)

    def __create_app_log_formatter(self) -> logging.Formatter:
        return logging.Formatter(
            fmt='%(asctime)s %(levelname)s [%(filename)s:%(lineno)d] %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S',
        )

    def __init_logger(self, loglevel: int):
        self.__logger: logging.Logger = (
            LoggerBuilder()
            .name(self.__class__.__name__)
            .logLevel(loglevel)
            .stdoutHandler()
            .formatter(self.__create_app_log_formatter())
            .build()
        )

    def use(self, middleware: Middleware):
        self.__middleware_chain.append(middleware)

    @property
    def request_handler(self) -> PyMVCHTTPRequestHandler:
        return self.__request_handler

    @property
    def logger(self) -> logging.Logger:
        return self.__logger


if __name__ == '__main__':
    pass
