import enum
import http
import io
import logging
import shutil
import typing
from abc import ABC, abstractmethod
from collections import UserDict
from email.message import Message
from urllib.parse import parse_qs, unquote_plus, urlsplit
from urllib.request import Request

from .action import Action, ActionParams, ActionResult, Redirect
from .cookie import Cookie, CookieHolder, SameSite
from .dispatcher import Dispatcher, DispatcherHolder
from .logging import LoggerBuilder
from .module import Module, ModuleTree
from .router import (
    RouteNotExistException,
    Router,
    UnsupportedHTTPMethodException,
)
from .session import (
    Session,
    SessionConfig,
    SessionContext,
    SessionContextBase,
    SessionFacade,
    SessionManager,
    SessionManagerConfig,
    SessionManagerDivider,
    SessionRule,
    SessionRulePriorities,
    UnhandledSessionContext,
)


class Utils:
    @classmethod
    def read_into_bytearray(
        cls, data: io.BufferedIOBase, length: int
    ) -> bytearray:
        buffer = bytearray(length)
        data.readinto(buffer)
        return buffer


class MultipleValueDict(UserDict):
    def __init__(self):
        super().__init__()

    def __setitem__(self, key, value):
        if key in self.data:
            self.data[key].append(value)
        else:
            self.data[key] = [value]


class HTTPStatusKey(enum.IntEnum):
    KEY_200_OK = 200
    KEY_301_MOVED_PERMANENTLY = 301
    KEY_302_FOUND = 302
    KEY_400_BAD_REQUEST = 400
    KEY_404_NOT_FOUND = 404
    KEY_405_METHOD_NOT_ALLOWED = 405
    KEY_500_INTERNAL_SERVER_ERROR = 500


class HTTPStatus:
    __mapping: typing.ClassVar[
        dict[HTTPStatusKey, tuple[enum.IntEnum, str]]
    ] = {
        HTTPStatusKey.KEY_200_OK: (http.HTTPStatus.OK, 'OK'),
        HTTPStatusKey.KEY_301_MOVED_PERMANENTLY: (
            http.HTTPStatus.MOVED_PERMANENTLY,
            'Moved Permanently',
        ),
        HTTPStatusKey.KEY_302_FOUND: (http.HTTPStatus.FOUND, 'Found'),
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
        return cls.__mapping[key]


class HTTPException(Exception):
    def __init__(self, code: int, phrase: str, detail: str):
        self.__code = code
        self.__phrase = phrase
        self.__detail = detail
        super().__init__(f'HTTPException occures. {code=} {phrase=} {detail=}')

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
        method: http.HTTPMethod,
        data=None,
        headers: dict[str, str] | None = None,
        origin_req_host: str | None = None,
        unverifiable: bool = False,
        client_address: tuple[str, int] | None = None,
    ):
        merged_headers = self.__merge_duplicated_headers(headers)

        super().__init__(
            url,
            data,
            merged_headers if merged_headers is not None else {},
            origin_req_host,
            unverifiable,
            method.name,
        )
        self.__parse_url()
        self.__client_host = (
            client_address[0] if client_address is not None else None
        )
        self.__client_port = (
            client_address[1] if client_address is not None else None
        )

    def __merge_duplicated_headers(
        self, headers: dict[str, str] | None = None
    ) -> dict[str, str] | None:
        if headers is None:
            return None

        merged_headers: dict[str, str] = {}
        multiple_dict = MultipleValueDict()
        for key, value in headers.items():
            multiple_dict[key] = value

        for key, values in multiple_dict.items():
            merged_headers[key] = '; '.join(values)

        return merged_headers

    def __parse_url(self):
        result = urlsplit(self.get_full_url())
        self.__path = result.path
        self.__decoded_path = self.__decode_urlencode(self.__path)
        self.__scheme = result.scheme
        self.__query_raw = result.query
        self.__fragment_part = result.fragment
        self.__decoded_fragment_part = self.__decode_urlencode(
            self.__fragment_part
        )
        self.__parse_queries()

    def __parse_queries(self):
        try:
            self.__queries = parse_qs(self.__query_raw, strict_parsing=True)
        except ValueError as e:
            raise BadRequestException('urllib.parse.parse_qs() failed') from e

    def __decode_urlencode(self, s: str):
        return unquote_plus(s)

    def get_header(self, header_name: str) -> str | None:
        return super().get_header(header_name.capitalize())

    @property
    def path(self) -> str:
        return self.__path

    @property
    def decoded_path(self) -> str:
        return self.__decoded_path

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
    def decoded_fragment_part(self) -> str:
        return self.__decoded_fragment_part

    @property
    def client_host(self) -> str | None:
        return self.__client_host

    @property
    def client_port(self) -> int | None:
        return self.__client_port


class PyMVCHTTPRequest(HTTPRequest):
    class ParseRequestBodyException(Exception):
        def __init__(self, detail):
            super().__init__(f'failed to parse request body. {detail=}')

    def __init__(
        self,
        url: str,
        method: http.HTTPMethod,
        data_type: PyMVCHTTPDataType | None = None,
        data=None,
        headers: dict | None = None,
        origin_req_host: str | None = None,
        unverifiable=False,
        client_address: tuple[str, int] | None = None,
        content_length: int = 0,
    ):
        super().__init__(
            url,
            method,
            data,
            headers if headers is not None else {},
            origin_req_host,
            unverifiable,
            client_address,
        )
        self.__data_type = data_type
        self.__sess_ctx = UnhandledSessionContext(None, None)
        self.__content_length = content_length
        self.__forms: dict[str, list[str]] = None
        self.__parse_body()

    def __can_process_data(self) -> bool:
        return not (
            self.data is None
            or self.__data_type is None
            or self.__content_length == 0
        )

    def __parse_body(self):
        if not self.__can_process_data():
            return

        content_type = self.get_header('Content-Type')
        if content_type == 'application/x-www-form-urlencoded':
            self.__parse_form_urlencoded_data()
        elif content_type is not None and content_type.startswith(
            'multipart/form-data;'
        ):
            self.parseMultipartFormData()

    def __parse_form_urlencoded_data(self):
        if not self.__can_process_data():
            return

        try:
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
        except TypeError as e:
            raise PyMVCHTTPRequest.ParseRequestBodyException(
                'type error occured'
            ) from e
        except Exception as e:
            raise PyMVCHTTPRequest.ParseRequestBodyException(
                'unexpected error occured'
            ) from e

    def parseMultipartFormData(self):
        raise NotImplementedError('must override in subclass')

    def getSessionCookies(
        self, session_cookie_names: list[str]
    ) -> list[tuple[str, str]] | None:
        """
        Cookieヘッダーから、セッションに利用するCookieの名前と値のタプルをリスト形式で返します。
        Cookieヘッダーが存在しない場合、Noneを返します。
        名前と値のタプルは、未検証状態で返すので、利用側で検証を実施してください。

        """
        if (cookie_header_value := self.__getCookieHeaderValue()) is None:
            return None

        cookies: list[tuple[str, str]] = []

        name_and_values = cookie_header_value.split('; ')
        for name_and_value in name_and_values:
            name, _, value = name_and_value.partition('=')
            if name in session_cookie_names:
                cookies.append((name, value))

        return cookies

    def __getCookieHeaderValue(self) -> str | None:
        return self.get_header('Cookie')

    @property
    def forms(self) -> dict[str, list[str]] | None:
        return self.__forms

    @property
    def content_length(self) -> int:
        return self.__content_length

    def getSession(self) -> Session:
        return self.__sess_ctx.getSession(False)

    def regenerateSession(self) -> Session:
        return self.__sess_ctx.getSession(True)

    def invalidateSession(self):
        self.__sess_ctx.invalidateSession()

    def setSessionContext(self, session_ctx: SessionContextBase):
        self.__sess_ctx = session_ctx


class Headers:
    class Params:
        def __init__(self):
            self.__params: dict[str, str | None] = {}

        def add(self, key: str, value: str | None):
            self.__params[key] = value

        def keys(self) -> list[str]:
            return self.__params.keys()

        def values(self) -> list[str | None]:
            return self.__params.values()

        def items(self) -> list[tuple[str, str | None]]:
            return self.__params.items()

        def toDict(self) -> dict[str, str | None]:
            return self.__params

        def __eq__(self, other: object) -> bool:
            if not isinstance(other, Headers.Params):
                return False

            if other is self:
                return True

            return self.__params == other.__params

    class Entry:
        def __init__(
            self,
            key: str,
            value: str,
            params: typing.Optional['Headers.Params'] = None,
        ):
            self.__key = key
            self.__value = value
            self.__params = params or Headers.Params()

        def __eq__(self, other: object) -> bool:
            if not isinstance(other, Headers.Entry):
                return False

            if other is self:
                return True

            return (
                self.__key == other.__key
                and self.__value == other.__value
                and self.__params == other.__params
            )

        def __hash__(self) -> int:
            return hash(
                (self.__key, self.__value, frozenset(self.__params.items()))
            )

        @property
        def key(self) -> str:
            return self.__key

        @property
        def value(self) -> str:
            return self.__value

        @property
        def params(self) -> typing.Optional['Headers.Params']:
            return self.__params

    def __init__(self):
        self.__headers: set[Headers.Entry] = set()

    def add(
        self,
        key: str,
        value: str,
        params: typing.Optional['Headers.Params'] = None,
    ):
        entry = Headers.Entry(key, value, params)
        self.__headers.add(entry)

    def keys(self) -> list[str]:
        return [entry.key for entry in self.__headers]

    def values(self) -> list[tuple[str, typing.Optional['Headers.Params']]]:
        return [(entry.value, entry.params) for entry in self.__headers]

    def items(
        self,
    ) -> list[tuple[str, tuple[str, typing.Optional['Headers.Params']]]]:
        return [
            (entry.key, (entry.value, entry.params)) for entry in self.__headers
        ]


class HeadersCookieAdapter:
    def __init__(self, headers: Headers):
        self.__headers = headers

    def addSetCookieHeader(self, cookie: Cookie):
        params = self.__createCookieHeaderParams(cookie)
        name = cookie.name
        value = cookie.value

        self.__headers.add('Set-Cookie', f'{name}={value}', params)

    def __createCookieHeaderParams(self, cookie: Cookie) -> Headers.Params:
        params = Headers.Params()
        self.__addCookieAttrs(cookie, params)
        return params

    def __addCookieAttrs(self, cookie: Cookie, to: Headers.Params):
        for key, value in cookie.getAttrs().items():
            to.add(key, value)


class PyMVCHTTPResponse:
    def __init__(
        self,
        code: int,
        phrase: str,
        headers: Headers | None = None,
        data_reader=None,
    ):
        self.__code = code
        self.__phrase = phrase
        self.__headers = Message()
        self.__data_reader = data_reader

        if headers is not None:
            for key, value_and_params in headers.items():
                value, params = value_and_params
                self.__headers.add_header(key, value, **params.toDict())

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

    @classmethod
    def redirect_codes(cls) -> list[int]:
        return [
            HTTPStatus.get(HTTPStatusKey.KEY_301_MOVED_PERMANENTLY)[0],
            HTTPStatus.get(HTTPStatusKey.KEY_302_FOUND)[0],
        ]

    def isRedirect(self) -> bool:
        return self.__code in PyMVCHTTPResponse.redirect_codes()


class ControllerActionParams(ActionParams):
    def __init__(
        self,
        req: PyMVCHTTPRequest,
        headers: Headers,
        cookie_holder: CookieHolder,
    ):
        self.__req = req
        self.__headers = headers
        self.__cookie_holder = cookie_holder

    def getSupportedArgsObject(self, arg_type: type) -> typing.Any:
        if self.__is_pymvc_http_request_subclass(arg_type):
            return self.__req
        elif self.__is_headers_type(arg_type):
            return self.__headers
        elif self.__is_cookie_holder_type(arg_type):
            return self.__cookie_holder
        else:
            return None

    def __is_pymvc_http_request_subclass(self, arg_type: type) -> bool:
        return issubclass(arg_type, PyMVCHTTPRequest)

    def __is_headers_type(self, arg_type: type) -> bool:
        return arg_type is Headers

    def __is_cookie_holder_type(self, arg_type: type) -> bool:
        return arg_type is CookieHolder


class ViewException(Exception):
    def __init__(self, detail: str):
        super().__init__(detail)


class RenderException(ViewException):
    def __init__(self, class_name: str):
        super().__init__(f'render exception occured. class={class_name}')


class View(ActionResult, ABC):
    def __init__(self, renderer: callable, data: [dict[str, any]]):
        self.__renderer = renderer
        self.__data = data

    def __render(self) -> str:
        return self.__renderer(**self.__data)

    def __renderToBytes(self, encoding: str = 'utf-8') -> bytes:
        text = self.__render()
        return text.encode(encoding)

    def toReader(self) -> (io.RawIOBase, int):
        try:
            _bytes = self.__renderToBytes('utf-8')
            return io.BytesIO(_bytes), len(_bytes)
        except Exception as e:
            raise RenderException(self.__class__.__name__) from e

    @property
    @abstractmethod
    def contentType(self) -> str:
        pass


class Html(View):
    @property
    def contentType(self) -> str:
        return 'text/html'


class Json(View):
    @property
    def contentType(self) -> str:
        return 'application/json'


class File(ActionResult):
    def __init__(self, src_stream: io.RawIOBase, length: int):
        self.__src_stream = src_stream
        self.__length = length
        self.__disposition = 'inline'
        self.__filename = None

    def disposition_inline(self) -> 'File':
        self.__disposition = 'inline'
        return self

    def disposition_attachment(self) -> 'File':
        self.__disposition = 'attachment'
        return self

    def filename(self, name: str) -> 'File':
        self.__filename = name
        return self

    def toReader(self) -> (io.RawIOBase, int):
        return self.__src_stream, self.__length

    def toContentDispositionHeaderValue(self) -> tuple[str, dict[str, str]]:
        """return tuple[value:str, params:dict[name:str, value:str]]"""
        params = (
            {'filename': self.__filename} if self.__filename is not None else {}
        )
        return self.__disposition, params

    @property
    def contentType(self) -> str:
        return 'application/octet-stream'


class TextFile(File):
    @property
    def contentType(self) -> str:
        return 'text/plain'


class CssFile(File):
    @property
    def contentType(self) -> str:
        return 'text/css'


class Middleware(ABC):
    class Chain:
        class Unit:
            def __init__(self, middleware=None):
                self.__middleware = middleware
                self.__next = None

            @property
            def next(self):
                return self.__next

            @next.setter
            def next(self, unit):
                self.__next = unit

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

                    def forward() -> PyMVCHTTPResponse:
                        return recursive(unit.next, req)

                    middleware = unit.value
                    return middleware.apply(req, forward)

            return recursive(self.__root.next, req)

    @abstractmethod
    def apply(
        req: PyMVCHTTPRequest,
        forward: typing.Callable[[None], PyMVCHTTPResponse],
    ) -> PyMVCHTTPResponse:
        """
        ... request handling
        res = forward() #
        ... response handling
        return res
        """


class HTTPRequestHandlerException(Exception):
    def __init__(self, detail: str):
        super().__init__(detail)


class UnhandledHTTPMethodException(HTTPRequestHandlerException):
    def __init__(self, http_method: http.HTTPMethod | str):
        super().__init__(f'unhandled HTTP method. {http_method=}')


class InternalHTTPRequestHandler(ABC):
    def __init__(self, app: 'PyMVCApplication', http_method: http.HTTPMethod):
        self._app: PyMVCApplication = app
        self._http_method: http.HTTPMethod = http_method

    @abstractmethod
    def __call__(self, req: PyMVCHTTPRequest) -> PyMVCHTTPResponse:
        pass

    def _select_route(self, req: PyMVCHTTPRequest) -> Router.SelectedRoute:
        return self._app.router.resolve(self._http_method, req.decoded_path)

    def getAction(
        self, req: PyMVCHTTPRequest, action_params: ControllerActionParams
    ) -> Action:
        selected_route = self._select_route(req)

        return Action(selected_route, action_params)

    def redirect(self, result: Redirect, headers: Headers) -> PyMVCHTTPResponse:
        headers.add(*result.toLocationHeader())
        http_status = (
            HTTPStatus.get(HTTPStatusKey.KEY_301_MOVED_PERMANENTLY)
            if result.isPermanentry
            else HTTPStatus.get(HTTPStatusKey.KEY_302_FOUND)
        )
        code, phrase = http_status
        res = PyMVCHTTPResponse(code, phrase, headers)
        return res

    def addContentLengthHeader(self, headers: Headers, lengh: int):
        headers.add('Content-Length', str(lengh))


class GETRequestHandler(InternalHTTPRequestHandler):
    def __init__(self, app: 'PyMVCApplication'):
        super().__init__(app, http.HTTPMethod.GET)

    def __call__(self, req: PyMVCHTTPRequest) -> PyMVCHTTPResponse:
        headers: Headers = Headers()
        cookie_holder: CookieHolder = CookieHolder()

        action = self.getAction(
            req, ControllerActionParams(req, headers, cookie_holder)
        )
        result = action.dispatch(self._app.dispatcherHolder)

        adapter = HeadersCookieAdapter(headers)
        for cookie in cookie_holder:
            adapter.addSetCookieHeader(cookie)

        if isinstance(result, Redirect):
            return self.redirect(result, headers)

        reader, content_length = result.toReader()
        self.addContentLengthHeader(headers, content_length)

        res = PyMVCHTTPResponse(
            *HTTPStatus.get(HTTPStatusKey.KEY_200_OK), headers, reader
        )

        return res


class POSTRequestHandler(InternalHTTPRequestHandler):
    def __init__(self, app: 'PyMVCApplication'):
        super().__init__(app, http.HTTPMethod.POST)

    def __call__(self, req: PyMVCHTTPRequest) -> PyMVCHTTPResponse:
        headers: Headers = Headers()
        cookie_holder: CookieHolder = CookieHolder()

        action = self.getAction(
            req, ControllerActionParams(req, headers, cookie_holder)
        )
        result = action.dispatch(self._app.dispatcherHolder)

        adapter = HeadersCookieAdapter(headers)
        for cookie in cookie_holder:
            adapter.addSetCookieHeader(cookie)

        if isinstance(result, Redirect):
            return self.redirect(result, headers)

        reader, content_length = result.toReader()
        self.addContentLengthHeader(headers, content_length)

        res = PyMVCHTTPResponse(
            *HTTPStatus.get(HTTPStatusKey.KEY_200_OK), headers, reader
        )

        return res


class HEADRequestHandler(InternalHTTPRequestHandler):
    def __init__(self, app: 'PyMVCApplication'):
        super().__init__(app, http.HTTPMethod.HEAD)

    def __call__(self, req: PyMVCHTTPRequest) -> PyMVCHTTPResponse:
        headers: Headers = Headers()
        cookie_holder: CookieHolder = CookieHolder()

        action = self.getAction(
            req, ControllerActionParams(req, headers, cookie_holder)
        )
        result = action.dispatch(self._app.dispatcherHolder)

        adapter = HeadersCookieAdapter(headers)
        for cookie in cookie_holder:
            adapter.addSetCookieHeader(cookie)

        if isinstance(result, Redirect):
            return self.redirect(result, headers)

        reader, content_length = result.toReader()
        self.addContentLengthHeader(headers, content_length)

        res = PyMVCHTTPResponse(
            *HTTPStatus.get(HTTPStatusKey.KEY_200_OK), headers, reader
        )

        return res


class PUTRequestHandler(InternalHTTPRequestHandler):
    def __init__(self, app: 'PyMVCApplication'):
        super().__init__(app, http.HTTPMethod.PUT)

    def __call__(self, req: PyMVCHTTPRequest) -> PyMVCHTTPResponse:
        headers: Headers = Headers()
        cookie_holder: CookieHolder = CookieHolder()

        action = self.getAction(
            req, ControllerActionParams(req, headers, cookie_holder)
        )
        result = action.dispatch(self._app.dispatcherHolder)

        adapter = HeadersCookieAdapter(headers)
        for cookie in cookie_holder:
            adapter.addSetCookieHeader(cookie)

        if isinstance(result, Redirect):
            return self.redirect(result, headers)

        reader, content_length = result.toReader()
        self.addContentLengthHeader(headers, content_length)

        res = PyMVCHTTPResponse(
            *HTTPStatus.get(HTTPStatusKey.KEY_200_OK), headers, reader
        )

        return res


class DELETERequestHandler(InternalHTTPRequestHandler):
    def __init__(self, app: 'PyMVCApplication'):
        super().__init__(app, http.HTTPMethod.DELETE)

    def __call__(self, req: PyMVCHTTPRequest) -> PyMVCHTTPResponse:
        headers: Headers = Headers()
        cookie_holder: CookieHolder = CookieHolder()

        action = self.getAction(
            req, ControllerActionParams(req, headers, cookie_holder)
        )
        result = action.dispatch(self._app.dispatcherHolder)

        adapter = HeadersCookieAdapter(headers)
        for cookie in cookie_holder:
            adapter.addSetCookieHeader(cookie)

        if isinstance(result, Redirect):
            return self.redirect(result, headers)

        reader, content_length = result.toReader()
        self.addContentLengthHeader(headers, content_length)

        res = PyMVCHTTPResponse(
            *HTTPStatus.get(HTTPStatusKey.KEY_200_OK), headers, reader
        )

        return res


class InternalHTTPRequestHandlerMapping(UserDict):
    def __init__(self, app: 'PyMVCApplication'):
        super().__init__()
        super().update(
            {
                http.HTTPMethod.GET: GETRequestHandler(app),
                http.HTTPMethod.HEAD: HEADRequestHandler(app),
                http.HTTPMethod.POST: POSTRequestHandler(app),
                http.HTTPMethod.PUT: PUTRequestHandler(app),
                http.HTTPMethod.DELETE: DELETERequestHandler(app),
            }
        )


class PyMVCHTTPHandler:
    def __init__(self, app: 'PyMVCApplication'):
        self.__app = app
        self.__session_cookie_names = (
            self.__app.sessionFacade.sessionCookieNames()
        )
        self.__handler_mapping: InternalHTTPRequestHandlerMapping = (
            InternalHTTPRequestHandlerMapping(self.__app)
        )

    def handleRequest(self, req: PyMVCHTTPRequest) -> PyMVCHTTPResponse:
        try:
            params = self.__create_session_context_params(req)
            session_ctx_class = self.__get_session_context_class(params)

            with session_ctx_class(*params) as ctx:
                req.setSessionContext(ctx)
                handler = self.__resolve_internal_handler(req)
                res = self.__app.middlewareChain.sequence(req, handler)
                self.__response_set_session_cookie_header(res, ctx)
                return res
        except (
            UnhandledHTTPMethodException,
            UnsupportedHTTPMethodException,
        ) as e:
            raise MethodNotAllowedException('invalid HTTP-Method') from e
        except RouteNotExistException as e:
            raise NotFoundException('route is not exist') from e
        except HTTPException:
            raise
        except Exception as e:
            raise InternalServerErrorException(
                'unexpected error occured'
            ) from e

    def __create_session_context_params(
        self, req: PyMVCHTTPRequest
    ) -> tuple[SessionManager | None, str | None]:
        """
        SessionContextの初期化に必要な、SessionManagerとセッションIDのタプルを返します。
        Cookieヘッダーが存在しない、かつ、パスにマッチするマネージャーがある場合、そのマネージャーとNoneのタプルを返します。
        Cookieヘッダーが存在しない、かつ、パスにマッチするマネージャーが無い場合、NoneとNoneのタプルを返します。
        それ以外の場合、セッション名(Cookieの値)とセッションパス(リクエストパス)にマッチするマネージャーと、セッションIDを返します。セッションIDの形式が不正な場合、セッションIDにはNoneが返されます。
        もし、セッション名にいずれのマネージャーもマッチしない場合、NoneとNoneのタプルを返します。
        """
        if (
            session_cookies := req.getSessionCookies(
                self.__session_cookie_names
            )
        ) is None:
            manager = self.__app.sessionFacade.getSessionManagerByPath(
                req.decoded_path
            )
            if manager is None:
                return (None, None)
            return (manager, None)

        session_manager_and_id = None
        for sess_name, sess_id in session_cookies:
            session_manager_and_id = (
                self.__app.sessionFacade.resolveSessionManagerAndID(
                    sess_name, sess_id, req.decoded_path
                )
            )
            if session_manager_and_id is not None:
                return session_manager_and_id

        return (None, None)

    def __get_session_context_class(
        self, context_params: tuple[SessionManager | None, str | None]
    ):
        if context_params == (None, None):
            return UnhandledSessionContext
        else:
            return SessionContext

    def __resolve_internal_handler(
        self, req: PyMVCHTTPRequest
    ) -> InternalHTTPRequestHandler:
        handler = self.__handler_mapping.get(req.get_method())
        if handler is None:
            raise UnhandledHTTPMethodException(req.get_method())

        return handler

    def __response_set_session_cookie_header(
        self, res: PyMVCHTTPResponse, ctx: SessionContext
    ):
        if (session_cookie := ctx.issueSessionCookie()) is not None:
            header = session_cookie.toSetCookieHeader()
            res.add_header(header[0], header[1], **header[2])


class PyMVCApplicationException(Exception):
    def __init__(self, detail: str):
        super().__init__(f'PyMVCApplication exception occured. {detail=}')


def _path_mapping(
    func: typing.Callable, path: str, http_method: http.HTTPMethod
):
    func._route: dict[str, http.HTTPMethod] = {
        'path': path,
        'http_method': http_method,
    }


def get(path: str = ''):
    def decorator(func):
        _path_mapping(func, path, http.HTTPMethod.GET)
        return func

    return decorator


def post(path: str = ''):
    def decorator(func):
        _path_mapping(func, path, http.HTTPMethod.POST)
        return func

    return decorator


def put(path: str = ''):
    def decorator(func):
        _path_mapping(func, path, http.HTTPMethod.PUT)
        return func

    return decorator


def delete(path: str = ''):
    def decorator(func):
        _path_mapping(func, path, http.HTTPMethod.DELETE)
        return func

    return decorator


CONTROLLABLE_HTTP_METHOD = [
    http.HTTPMethod.GET,
    http.HTTPMethod.POST,
    http.HTTPMethod.PUT,
    http.HTTPMethod.DELETE,
]


class NotControllableHTTPMethodExcption(PyMVCApplicationException):
    def __init__(self, http_method: http.HTTPMethod):
        super().__init__(f'HTTP-Method:{http_method.name} is not controllable')


class DuplicatedPathMappingException(PyMVCApplicationException):
    def __init__(
        self,
        http_method: http.HTTPMethod,
        path: str,
        class_name: str,
        prev_method_name: str,
        current_method_name: str,
    ):
        super().__init__(
            'duplicate path mapping detected. '
            f'{http_method=} {path=} '
            f'class={class_name} '
            f'prev_method={prev_method_name} '
            f'current_method={current_method_name}'
        )


def controller(base_path: str = ''):
    def controllable(http_method: http.HTTPMethod) -> bool:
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

                    mapping = routes.setdefault(http_method, {})
                    path = base_path + route['path']

                    if path in mapping:
                        raise DuplicatedPathMappingException(
                            http_method,
                            path,
                            cls.__name__,
                            method_name,
                            mapping[path][1],
                        )

                    mapping[path] = (cls, method_name)
            return routes

        cls._get_routes = get_routes
        return cls

    return decorator


DEFAULT_SESSION_PRIORITY = 0
DEFAULT_SESSION_ID_BYTES = 32
DEFAULT_SESSION_TIMEOUT_SEC = 3600
DEFAULT_SESSION_COOKIE_NAME = 'SESSIONID'
DEFAULT_SESSION_COOKIE_ATTR_PATH = '/'
DEFAULT_SESSION_COOKIE_ATTR_DOMAIN = ''
DEFAULT_SESSION_COOKIE_ATTR_MAX_AGE = f'{DEFAULT_SESSION_TIMEOUT_SEC}'
DEFAULT_SESSION_COOKIE_ATTR_SECURE = True
DEFAULT_SESSION_COOKIE_ATTR_HTTPONLY = True
DEFAULT_SESSION_COOKIE_ATTR_SAMESITE = SameSite.LAX


class PyMVCApplication:
    DEFAULT_SESSION_CONFIG: SessionConfig = SessionConfig(
        priority=DEFAULT_SESSION_PRIORITY,
        sess_id_bytes=DEFAULT_SESSION_ID_BYTES,
        sess_timeout_sec=DEFAULT_SESSION_TIMEOUT_SEC,
        cookie_name=DEFAULT_SESSION_COOKIE_NAME,
        cookie_attr_path=DEFAULT_SESSION_COOKIE_ATTR_PATH,
        cookie_attr_domain=DEFAULT_SESSION_COOKIE_ATTR_DOMAIN,
        cookie_attr_max_age=DEFAULT_SESSION_COOKIE_ATTR_MAX_AGE,
        cookie_attr_samesite=DEFAULT_SESSION_COOKIE_ATTR_SAMESITE,
        cookie_attr_secure=DEFAULT_SESSION_COOKIE_ATTR_SECURE,
        cookie_attr_httponly=DEFAULT_SESSION_COOKIE_ATTR_HTTPONLY,
    )

    class InitializeException(PyMVCApplicationException):
        def __init__(self):
            super().__init__(
                'error occured during PyMVCApplication initialization'
            )

    def __init__(
        self,
        module: Module,
        session_manager_cfg: SessionManagerConfig,
        *,
        session_cfgs: list[SessionConfig] | None = None,
        fw_loglevel: int = logging.INFO,
    ):
        try:
            self.__init_application(
                module,
                session_manager_cfg,
                session_cfgs=session_cfgs,
                fw_loglevel=fw_loglevel,
            )
        except Exception as e:
            raise PyMVCApplication.InitializeException() from e

    def __init_application(
        self,
        module: Module,
        session_manager_cfg: SessionManagerConfig,
        *,
        session_cfgs: list[SessionConfig] | None = None,
        fw_loglevel: int = logging.INFO,
    ):
        self.__module_tree = self.__create_module_tree(module)
        self.__router = self.__create_router()
        self.__middleware_chain = Middleware.Chain()
        self.__logger = self.__create_logger(fw_loglevel)
        self.__dispatcher_holder = DispatcherHolder()
        self.__init_session_facade(session_manager_cfg, session_cfgs)

    def __init_session_facade(
        self,
        session_manager_cfg: SessionManagerConfig,
        session_cfgs: list[SessionConfig] | None = None,
    ):
        session_cfgs = (
            session_cfgs
            if session_cfgs is not None
            else [PyMVCApplication.DEFAULT_SESSION_CONFIG]
        )
        self.__session_facade = self.__create_session_facade(
            session_cfgs, session_manager_cfg
        )

    def __create_module_tree(self, module: Module) -> ModuleTree:
        module_tree: ModuleTree = ModuleTree(module)
        module_tree.build()
        return module_tree

    def __create_router(self) -> Router:
        router: Router = Router()

        def consumer(module: Module):
            for controller_cls in module.controllers():
                if not hasattr(controller_cls, '_get_routes'):
                    raise Module.InvalidControllerStatusException(
                        'controller class is not decorated with '
                        "@controller'. "
                        f'class={controller_cls.__name__}'
                    )
                routes = controller_cls._get_routes()
                for http_method, route in routes.items():
                    for path, action in route.items():
                        router.register(http_method, path, action)

        self.__module_tree.consumeNodes(consumer)

        return router

    def __compile_router(self):
        self.__router.compileRoutes()

    def __create_app_log_formatter(self) -> logging.Formatter:
        return logging.Formatter(
            fmt='%(asctime)s %(levelname)s [%(filename)s:%(lineno)d] %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S',
        )

    def __create_logger(self, loglevel: int) -> logging.Logger:
        logger: logging.Logger = (
            LoggerBuilder()
            .name(self.__class__.__name__)
            .logLevel(loglevel)
            .stdoutHandler()
            .formatter(self.__create_app_log_formatter())
            .build()
        )
        return logger

    def __create_session_facade(
        self,
        session_cfgs: list[SessionConfig],
        session_manager_cfg: SessionManagerConfig,
    ) -> SessionRulePriorities:
        priorities = SessionRulePriorities()
        divider = SessionManagerDivider()
        for session_cfg in session_cfgs:
            rule = SessionRule(session_cfg)
            priorities.setRule(session_cfg.priority, rule)
            manager = self.__instantiate_session_manager(
                session_cfg, session_manager_cfg
            )
            divider.addSessionRuleAndManager(rule, manager)

        return SessionFacade(priorities, divider)

    def __instantiate_session_manager(
        self,
        session_cfg: SessionConfig,
        session_manager_cfg: SessionManagerConfig,
    ) -> SessionManager:
        clazz = session_manager_cfg.sessionManagerClass
        if not issubclass(clazz, SessionManager):
            raise TypeError(
                'invalid type. Must be subclass of SessionManager.'
                f' class={clazz.__name__}'
            )

        return clazz(session_cfg, session_manager_cfg.sessionDriver)

    def __prepare_dispatch_holder(self):
        for routes in self.__router.routes().values():
            for route in routes:
                if not self.__dispatcher_holder.hasRegistered(route.clazz):
                    dispatcher = Dispatcher(route.clazz)
                    self.__dispatcher_holder.addDispatcher(
                        route.clazz, dispatcher
                    )

    def use(self, middleware: Middleware):
        self.__middleware_chain.append(middleware)

    def prepare(self):
        self.__compile_router()
        self.__prepare_dispatch_holder()

    def createPyMVCHTTPHandler(self) -> PyMVCHTTPHandler:
        return PyMVCHTTPHandler(self)

    @classmethod
    def run(
        cls,
        module: Module,
        session_manager_cfg: SessionManagerConfig,
        *,
        session_cfgs: list[SessionConfig] | None = None,
        fw_loglevel: int = logging.INFO,
    ) -> 'PyMVCApplication':
        try:
            app = PyMVCApplication(
                module,
                session_manager_cfg,
                session_cfgs=session_cfgs,
                fw_loglevel=fw_loglevel,
            )
            app.prepare()
            return app
        except Exception as e:
            raise PyMVCApplicationException(
                'PyMVCApplication.run() failed'
            ) from e

    @property
    def logger(self) -> logging.Logger:
        return self.__logger

    @property
    def router(self) -> Router:
        return self.__router

    @property
    def middlewareChain(self) -> Middleware.Chain:
        return self.__middleware_chain

    @property
    def dispatcherHolder(self) -> DispatcherHolder:
        return self.__dispatcher_holder

    @property
    def sessionFacade(self) -> SessionFacade:
        return self.__session_facade


if __name__ == '__main__':
    pass
