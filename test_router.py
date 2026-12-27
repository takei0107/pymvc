import http

import pytest

from router import (
    URL_PARAM_CAPTURE_PATTERN_SUPPLIER,
    RouteNotExistException,
    Router,
    RouterException,
    UnsupportedHTTPMethodException,
)


def test_URL_PAMAM_CAPTURE_PATTERN_SUPPLIER():
    s = 'test'
    assert URL_PARAM_CAPTURE_PATTERN_SUPPLIER(s) == f'(?P<{s}>[^/]+)'


class ExampleController:
    pass


def test_resolve_returns_controller_action_and_typed_url_params():
    router = Router()
    router.register(
        http.HTTPMethod.GET,
        '/items/{item_id:int}/price/{amount:float}/{label}',
        (ExampleController, 'show'),
    )
    router.compileRoutes()

    selected = router.resolve(
        http.HTTPMethod.GET, '/items/42/price/12.5/sale'
    )

    assert selected.route.controller is ExampleController
    assert selected.route.method_name == 'show'
    assert selected.match_result.getParams() == {
        'item_id': 42,
        'amount': 12.5,
        'label': 'sale',
    }


def test_resolve_requires_full_path_match():
    router = Router()
    router.register(
        http.HTTPMethod.GET,
        '/items/{item_id:int}',
        (ExampleController, 'show'),
    )
    router.compileRoutes()

    with pytest.raises(RouteNotExistException):
        router.resolve(http.HTTPMethod.GET, '/items/42/extra')


def test_get_route_is_also_available_for_head():
    router = Router()
    router.register(http.HTTPMethod.GET, '/health', (ExampleController, 'check'))
    router.compileRoutes()

    selected = router.resolve(http.HTTPMethod.HEAD, '/health')

    assert selected.route.controller is ExampleController
    assert selected.route.method_name == 'check'


def test_resolve_raises_for_unsupported_http_method():
    router = Router()

    with pytest.raises(UnsupportedHTTPMethodException):
        router.resolve(http.HTTPMethod.PATCH, '/')


def test_route_rejects_unsupported_url_parameter_type():
    router = Router()
    router.register(
        http.HTTPMethod.GET,
        '/items/{item_id:decimal}',
        (ExampleController, 'show'),
    )

    with pytest.raises(ValueError, match='invalid type: decimal'):
        router.compileRoutes()


def test_route_match_requires_compilation():
    route = Router.Route('/health', (ExampleController, 'check'))

    with pytest.raises(RouterException, match='route has not compiled'):
        route.match('/health')
