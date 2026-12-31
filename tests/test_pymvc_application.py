import http
import logging

import pytest

from pymvc import (
    Html,
    InvalidURLParamTypeException,
    Middleware,
    Module,
    ModuleTree,
    PyMVCApplication,
    PyMVCApplicationException,
    PyMVCHTTPRequest,
    PyMVCHTTPResponse,
    Router,
    controller,
    get,
)


class AppModule(Module):
    def __init__(self, controllers=(), imports=()):
        self._controllers = list(controllers)
        self._imports = list(imports)

    def imports(self):
        return self._imports

    def controllers(self):
        return self._controllers


@controller('/api')
class ApplicationController:
    @get('/ready')
    def ready(self) -> Html:
        return Html(lambda: '<p>ready</p>', {})


@pytest.fixture(autouse=True)
def cleanup_application_logger():
    logger = logging.getLogger(PyMVCApplication.__name__)
    existing_handlers = list(logger.handlers)
    previous_level = logger.level

    yield

    for handler in list(logger.handlers):
        if handler not in existing_handlers:
            logger.removeHandler(handler)
            handler.close()
    logger.setLevel(previous_level)


def test_application_initializes_its_core_features():
    app = PyMVCApplication(
        AppModule([ApplicationController]), fw_loglevel=logging.DEBUG
    )

    assert isinstance(app.router, Router)
    assert app.router.routes()[http.HTTPMethod.GET].searchRoute(
        '/api/ready'
    ).clazz is ApplicationController
    assert isinstance(app.middlewareChain, Middleware.Chain)
    assert isinstance(app.logger, logging.Logger)
    assert app.logger.name == PyMVCApplication.__name__
    assert app.logger.level == logging.DEBUG
    assert app.logger.handlers[-1].level == logging.DEBUG
    assert not app.dispatcherHolder.hasRegistered(ApplicationController)


def test_use_registers_multiple_middlewares_in_order():
    events = []

    class RecordingMiddleware(Middleware):
        def __init__(self, name):
            self.name = name

        def apply(self, req, next):
            events.append(f'{self.name} before')
            response = next()
            events.append(f'{self.name} after')
            return response

    app = PyMVCApplication(AppModule())
    app.use(RecordingMiddleware('first'))
    app.use(RecordingMiddleware('second'))
    request = PyMVCHTTPRequest(
        'http://example.test/resource',
        method=http.HTTPMethod.GET,
        sess_ctx=None,
    )

    def finish(_):
        events.append('request')
        return PyMVCHTTPResponse(200, 'OK')

    response = app.middlewareChain.sequence(request, finish)

    assert events == [
        'first before',
        'second before',
        'request',
        'second after',
        'first after',
    ]
    assert response.code == 200


def test_run_prepares_application_and_handles_request():
    app = PyMVCApplication.run(AppModule([ApplicationController]))

    assert isinstance(app, PyMVCApplication)
    assert app.dispatcherHolder.hasRegistered(ApplicationController)

    request = PyMVCHTTPRequest(
        'http://example.test/api/ready',
        method=http.HTTPMethod.GET,
        sess_ctx=None,
    )
    response = app.createPyMVCHTTPHandler().handleRequest(request)

    assert response.code == 200
    assert b''.join(response.generateChunks()) == b'<p>ready</p>'
    assert response.headers.get('Content-Length') == '12'


def test_initialization_failure_raises_initialize_exception():
    class UndecoratedController:
        pass

    with pytest.raises(PyMVCApplication.InitializeException) as exc_info:
        PyMVCApplication(AppModule([UndecoratedController]))

    assert isinstance(
        exc_info.value.__cause__, Module.InvalidControllerStatusException
    )


def test_initialization_failure_wraps_module_import_cycle():
    module = AppModule()
    module._imports.append(module)

    with pytest.raises(PyMVCApplication.InitializeException) as exc_info:
        PyMVCApplication(module)

    assert isinstance(
        exc_info.value.__cause__,
        ModuleTree.DetectCirculationModuleImportException,
    )


def test_run_wraps_prepare_failure_with_application_exception():
    @controller()
    class InvalidRouteController:
        @get('/items/{item_id:date}')
        def get_item(self) -> Html:
            return Html(lambda: 'item', {})

    with pytest.raises(
        PyMVCApplicationException,
        match=r'PyMVCApplication.run\(\) failed',
    ) as exc_info:
        PyMVCApplication.run(AppModule([InvalidRouteController]))

    assert isinstance(exc_info.value.__cause__, InvalidURLParamTypeException)


def test_run_wraps_initialization_failure_with_application_exception():
    class UndecoratedController:
        pass

    with pytest.raises(
        PyMVCApplicationException,
        match=r'PyMVCApplication.run\(\) failed',
    ) as exc_info:
        PyMVCApplication.run(AppModule([UndecoratedController]))

    assert isinstance(
        exc_info.value.__cause__, PyMVCApplication.InitializeException
    )
    assert isinstance(
        exc_info.value.__cause__.__cause__,
        Module.InvalidControllerStatusException,
    )
