import http
import importlib
import io
from types import SimpleNamespace
from typing import ClassVar

import pytest

from pymvc import (
    ActionResult,
    Cookie,
    CookieBuilder,
    DELETERequestHandler,
    Dispatcher,
    DispatcherHolder,
    GETRequestHandler,
    Headers,
    HEADRequestHandler,
    InternalServerErrorException,
    MethodInvokeException,
    MethodNotAllowedException,
    Middleware,
    POSTRequestHandler,
    PUTRequestHandler,
    PyMVCHTTPHandler,
    PyMVCHTTPRequest,
    Router,
    args_attributes,
)
from pymvc.pymvc import InternalHTTPRequestHandlerMapping


class ResponseResult(ActionResult):
    def __init__(self, body: bytes):
        self.body = body

    def toReader(self) -> tuple[io.RawIOBase, int]:
        return io.BytesIO(self.body), len(self.body)

    @property
    def contentType(self) -> str:
        return 'text/plain'


class RequestHandlerController:
    invocation_count = 0

    @args_attributes('request', PyMVCHTTPRequest)
    @args_attributes('headers', Headers)
    def handle(self, request: PyMVCHTTPRequest, headers: Headers) -> ResponseResult:
        type(self).invocation_count += 1
        return ResponseResult(request.get_method().encode())

    def fail(self) -> ResponseResult:
        raise ValueError('request handler failed')


class HeaderMiddleware(Middleware):
    def __init__(self, name: str, value: str):
        self.name = name
        self.value = value

    def apply(self, req, next):
        response = next()
        response.add_header(self.name, self.value)
        return response


class RecordingMiddleware(Middleware):
    def __init__(self, name: str, events: list[str]):
        self.name = name
        self.events = events

    def apply(self, req, next):
        self.events.append(f'{self.name} before')
        response = next()
        self.events.append(f'{self.name} after')
        return response


class RaisingMiddleware(Middleware):
    def __init__(self, name: str, events: list[str]):
        self.name = name
        self.events = events

    def apply(self, req, next):
        self.events.append(f'{self.name} before')
        raise RuntimeError(f'{self.name} failed')


class RecordingSessionContext:
    instances: ClassVar[list['RecordingSessionContext']] = []
    exit_exceptions: ClassVar[list[type[Exception] | None]] = []

    def __init__(self, manager, session_id):
        self.manager = manager
        self.session_id = session_id
        type(self).instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        type(self).exit_exceptions.append(exc_type)
        return False

    def getSession(self, regenerate=False):
        return self

    def invalidateSession(self):
        pass

    def issueSessionCookie(self):
        return None


class CookieIssuingSessionContext(RecordingSessionContext):
    cookie: ClassVar[Cookie | None] = None

    def issueSessionCookie(self):
        return type(self).cookie


class SessionObservingMiddleware(Middleware):
    def __init__(self):
        self.context = None

    def apply(self, req, next):
        self.context = req.getSession()
        return next()


def make_app(middlewares=(), method_name: str = 'handle'):
    router = Router()
    for method in (
        http.HTTPMethod.GET,
        http.HTTPMethod.POST,
        http.HTTPMethod.PUT,
        http.HTTPMethod.DELETE,
    ):
        router.register(
            method, '/resource', (RequestHandlerController, method_name)
        )
    router.compileRoutes()

    dispatcher_holder = DispatcherHolder()
    dispatcher_holder.addDispatcher(
        RequestHandlerController, Dispatcher(RequestHandlerController)
    )

    middleware_chain = Middleware.Chain()
    for middleware in middlewares:
        middleware_chain.append(middleware)

    session_manager = object()
    session_facade = SimpleNamespace(
        sessionCookieNames=list,
        getSessionManagerByPath=lambda path: session_manager,
        resolveSessionManager=lambda name, path: None,
    )

    return SimpleNamespace(
        router=router,
        dispatcherHolder=dispatcher_holder,
        middlewareChain=middleware_chain,
        sessionFacade=session_facade,
    )


def make_request(
    method: http.HTTPMethod = http.HTTPMethod.GET,
) -> PyMVCHTTPRequest:
    return PyMVCHTTPRequest('http://example.test/resource', method=method)


def response_body(response) -> bytes:
    return b''.join(response.generateChunks())


def test_handler_returns_expected_response_without_middleware():
    handler = PyMVCHTTPHandler(make_app())

    response = handler.handleRequest(make_request())

    assert response.code == 200
    assert response_body(response) == b'GET'
    assert response.headers.get('Content-Length') == '3'
    assert response.headers.get('Set-Cookie') is None


@pytest.mark.parametrize('method', list(http.HTTPMethod))
def test_internal_http_request_handler_mapping_get_covers_all_http_methods(
    method,
):
    mapping = InternalHTTPRequestHandlerMapping(make_app())
    expected_handlers = {
        http.HTTPMethod.GET: GETRequestHandler,
        http.HTTPMethod.HEAD: HEADRequestHandler,
        http.HTTPMethod.POST: POSTRequestHandler,
        http.HTTPMethod.PUT: PUTRequestHandler,
        http.HTTPMethod.DELETE: DELETERequestHandler,
    }

    handler = mapping.get(method)
    if method in expected_handlers:
        assert isinstance(handler, expected_handlers[method])
    else:
        assert handler is None


def test_internal_http_request_handler_mapping_contains_all_supported_methods():
    mapping = InternalHTTPRequestHandlerMapping(make_app())

    assert set(mapping.keys()) == {
        http.HTTPMethod.GET,
        http.HTTPMethod.HEAD,
        http.HTTPMethod.POST,
        http.HTTPMethod.PUT,
        http.HTTPMethod.DELETE,
    }


@pytest.mark.parametrize(
    ('cookie', 'expected_header'),
    [
        (
            CookieBuilder('session_id', 'abc123').build(),
            'session_id=abc123; secure; httponly',
        ),
        (
            CookieBuilder('session_id', 'xyz789')
            .path('/account')
            .domain('example.test')
            .max_age('300')
            .secure(False)
            .httponly(False)
            .build(),
            (
                'session_id=xyz789; path="/account"; '
                'domain="example.test"; max-age="300"'
            ),
        ),
    ],
    ids=['secure-and-httponly', 'configured-cookie-attributes'],
)
def test_handler_sets_session_cookie_header_with_expected_value_and_attributes(
    monkeypatch, cookie, expected_header
):
    pymvc_module = importlib.import_module('pymvc.pymvc')
    monkeypatch.setattr(
        pymvc_module, 'SessionContext', CookieIssuingSessionContext
    )
    CookieIssuingSessionContext.cookie = cookie
    app = make_app()

    response = PyMVCHTTPHandler(app).handleRequest(make_request())

    assert response.headers.get('Set-Cookie') == expected_header


def test_handler_uses_decoded_path_for_routing_and_session_manager_lookup():
    app = make_app()
    app.router.register(
        http.HTTPMethod.GET, '/café', (RequestHandlerController, 'handle')
    )
    app.router.compileRoutes()
    resolved_paths = []
    session_manager = object()
    app.sessionFacade = SimpleNamespace(
        sessionCookieNames=list,
        getSessionManagerByPath=lambda path: resolved_paths.append(path)
        or session_manager,
        resolveSessionManagerAndID=lambda name, session_id, path: None,
    )
    request = PyMVCHTTPRequest(
        'http://example.test/caf%C3%A9', method=http.HTTPMethod.GET
    )

    response = PyMVCHTTPHandler(app).handleRequest(request)

    assert response.code == 200
    assert response_body(response) == b'GET'
    assert resolved_paths == ['/café']


def test_handler_sets_session_context_on_request(monkeypatch):
    pymvc_module = importlib.import_module('pymvc.pymvc')
    monkeypatch.setattr(pymvc_module, 'SessionContext', RecordingSessionContext)
    RecordingSessionContext.instances = []
    RecordingSessionContext.exit_exceptions = []
    middleware = SessionObservingMiddleware()
    app = make_app([middleware])
    manager = app.sessionFacade.getSessionManagerByPath('/resource')

    response = PyMVCHTTPHandler(app).handleRequest(make_request())

    assert response.code == 200
    assert len(RecordingSessionContext.instances) == 1
    context = RecordingSessionContext.instances[0]
    assert context.manager is manager
    assert context.session_id is None
    assert middleware.context is context
    assert RecordingSessionContext.exit_exceptions == [None]


def test_handler_converts_exception_inside_session_context_and_reraises(
    monkeypatch,
):
    pymvc_module = importlib.import_module('pymvc.pymvc')
    monkeypatch.setattr(pymvc_module, 'SessionContext', RecordingSessionContext)
    RecordingSessionContext.instances = []
    RecordingSessionContext.exit_exceptions = []
    app = make_app([RaisingMiddleware('failure', [])])

    with pytest.raises(InternalServerErrorException) as exc_info:
        PyMVCHTTPHandler(app).handleRequest(make_request())

    assert exc_info.value.code == 500
    assert isinstance(exc_info.value.__cause__, RuntimeError)
    assert str(exc_info.value.__cause__) == 'failure failed'
    assert RecordingSessionContext.exit_exceptions == [RuntimeError]


def test_handler_returns_expected_response_with_one_middleware():
    app = make_app([HeaderMiddleware('X-First', 'first')])

    response = PyMVCHTTPHandler(app).handleRequest(make_request())

    assert response.code == 200
    assert response_body(response) == b'GET'
    assert response.headers.get('X-First') == 'first'


def test_handler_returns_expected_response_with_multiple_middlewares():
    app = make_app(
        [
            HeaderMiddleware('X-First', 'first'),
            HeaderMiddleware('X-Second', 'second'),
        ]
    )

    response = PyMVCHTTPHandler(app).handleRequest(make_request())

    assert response.code == 200
    assert response_body(response) == b'GET'
    assert response.headers.get('X-First') == 'first'
    assert response.headers.get('X-Second') == 'second'


@pytest.mark.parametrize(
    ('method', 'handler_type'),
    [
        (http.HTTPMethod.GET, GETRequestHandler),
        (http.HTTPMethod.HEAD, HEADRequestHandler),
        (http.HTTPMethod.POST, POSTRequestHandler),
        (http.HTTPMethod.PUT, PUTRequestHandler),
        (http.HTTPMethod.DELETE, DELETERequestHandler),
    ],
)
def test_internal_handler_returns_response_for_each_http_method(
    method, handler_type
):
    app = make_app()

    response = handler_type(app)(make_request(method))

    assert response.code == 200
    assert response_body(response) == method.value.encode()


def test_handler_converts_unsupported_http_method_to_method_not_allowed():
    handler = PyMVCHTTPHandler(make_app())

    with pytest.raises(MethodNotAllowedException) as exc_info:
        handler.handleRequest(make_request(http.HTTPMethod.PATCH))

    assert exc_info.value.code == 405


def test_handler_converts_request_processing_exception_to_internal_error():
    handler = PyMVCHTTPHandler(make_app(method_name='fail'))

    with pytest.raises(InternalServerErrorException) as exc_info:
        handler.handleRequest(make_request())

    assert exc_info.value.code == 500
    assert isinstance(exc_info.value.__cause__, MethodInvokeException)


def test_handler_converts_middleware_exception_to_internal_error_and_stops_chain():
    events: list[str] = []
    RequestHandlerController.invocation_count = 0
    app = make_app(
        [
            RecordingMiddleware('first', events),
            RaisingMiddleware('middle', events),
            RecordingMiddleware('last', events),
        ]
    )

    with pytest.raises(InternalServerErrorException) as exc_info:
        PyMVCHTTPHandler(app).handleRequest(make_request())

    assert exc_info.value.code == 500
    assert isinstance(exc_info.value.__cause__, RuntimeError)
    assert events == ['first before', 'middle before']
    assert RequestHandlerController.invocation_count == 0
