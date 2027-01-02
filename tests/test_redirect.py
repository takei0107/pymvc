import http
from types import SimpleNamespace

import pytest

from pymvc import (
    DELETERequestHandler,
    Dispatcher,
    DispatcherHolder,
    GETRequestHandler,
    Middleware,
    POSTRequestHandler,
    PUTRequestHandler,
    PyMVCHTTPHandler,
    PyMVCHTTPRequest,
    Router,
)
from pymvc.action import Redirect


class RedirectController:
    def temporary(self) -> Redirect:
        return Redirect('/destination')

    def permanent(self) -> Redirect:
        return Redirect('/destination').permanently()


def make_app(method: http.HTTPMethod, action_name: str):
    router = Router()
    router.register(method, '/source', (RedirectController, action_name))
    router.compileRoutes()

    dispatcher_holder = DispatcherHolder()
    dispatcher_holder.addDispatcher(
        RedirectController, Dispatcher(RedirectController)
    )

    return SimpleNamespace(
        router=router,
        dispatcherHolder=dispatcher_holder,
        middlewareChain=Middleware.Chain(),
        sessionFacade=SimpleNamespace(
            sessionCookieNames=list,
            getSessionManagerByPath=lambda path: object(),
            resolveSessionManager=lambda name, path: None,
        ),
    )


@pytest.mark.parametrize(
    ('method', 'handler_type'),
    [
        (http.HTTPMethod.GET, GETRequestHandler),
        (http.HTTPMethod.POST, POSTRequestHandler),
        (http.HTTPMethod.PUT, PUTRequestHandler),
        (http.HTTPMethod.DELETE, DELETERequestHandler),
    ],
)
@pytest.mark.parametrize(
    ('action_name', 'expected_code', 'expected_phrase'),
    [
        ('temporary', http.HTTPStatus.FOUND, 'Found'),
        ('permanent', http.HTTPStatus.MOVED_PERMANENTLY, 'Moved Permanently'),
    ],
)
def test_redirect_response_has_expected_status_and_location_header(
    method, handler_type, action_name, expected_code, expected_phrase
):
    app = make_app(method, action_name)
    request = PyMVCHTTPRequest('http://example.test/source', method=method)

    response = PyMVCHTTPHandler(app).handleRequest(request)

    assert response.code == expected_code
    assert response.phrase == expected_phrase
    assert response.headers.get('Location') == '/destination'
    assert response.isRedirect()


def test_temporary_redirect_defaults_to_302():
    redirect = Redirect('/destination')

    assert redirect.location == '/destination'
    assert redirect.isPermanentry is False
    assert redirect.toLocationHeader() == ('Location', '/destination')


def test_permanently_marks_redirect_as_301():
    redirect = Redirect('/destination')

    result = redirect.permanently()

    assert result is redirect
    assert redirect.isPermanentry is True

