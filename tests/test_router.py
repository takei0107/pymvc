import http
import re

import pytest

from pymvc import (
    PATH_CAPTURE_PATTERN,
    URL_PARAM_CAPTURE_PATTERN_SUPPLIER,
    DuplicatedRouteException,
    InvalidURLParamTypeException,
    RouteNotExistException,
    Router,
    RouterException,
    UnsupportedHTTPMethodException,
)


def test_URL_PAMAM_CAPTURE_PATTERN_SUPPLIER():
    s = 'test'
    assert URL_PARAM_CAPTURE_PATTERN_SUPPLIER(s) == f'(?P<{s}>[^/]+)'


def test_PATH_CAPTURE_PATTERN():
    pattern = re.compile(PATH_CAPTURE_PATTERN)

    assert pattern.fullmatch('{item_id}')
    typed_match = pattern.fullmatch('{item_id:int}')
    assert typed_match
    assert typed_match.groups() == ('item_id', 'int')
    assert pattern.fullmatch('{item-id}') is None
    assert pattern.fullmatch('{item_id:}') is None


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

    selected = router.resolve(http.HTTPMethod.GET, '/items/42/price/12.5/sale')

    assert selected.route.clazz is ExampleController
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
    router.register(
        http.HTTPMethod.GET, '/health', (ExampleController, 'check')
    )
    router.compileRoutes()

    selected = router.resolve(http.HTTPMethod.HEAD, '/health')

    assert selected.route.clazz is ExampleController
    assert selected.route.method_name == 'check'


def test_same_path_resolves_to_route_for_each_http_method():
    router = Router()
    router.register(
        http.HTTPMethod.GET,
        '/items/{item_id}',
        (ExampleController, 'show'),
    )
    router.register(
        http.HTTPMethod.POST,
        '/items/{item_id}',
        (ExampleController, 'create'),
    )
    router.compileRoutes()

    get_route = router.resolve(http.HTTPMethod.GET, '/items/42')
    post_route = router.resolve(http.HTTPMethod.POST, '/items/42')

    assert get_route.route.method_name == 'show'
    assert post_route.route.method_name == 'create'

    with pytest.raises(RouteNotExistException):
        router.resolve(http.HTTPMethod.DELETE, '/items/42')


def test_route_with_fewer_url_params_is_selected():
    router = Router()
    router.register(
        http.HTTPMethod.GET,
        '/items/{item_id:int}/view',
        (ExampleController, 'specific_view'),
    )
    router.register(
        http.HTTPMethod.GET,
        '/items/{item_id:int}/{section}',
        (ExampleController, 'generic_view'),
    )
    router.compileRoutes()

    selected = router.resolve(http.HTTPMethod.GET, '/items/42/view')

    assert selected.route.method_name == 'specific_view'
    assert selected.match_result.getParams() == {'item_id': 42}


def test_resolve_raises_for_unsupported_http_method():
    router = Router()

    with pytest.raises(UnsupportedHTTPMethodException):
        router.resolve(http.HTTPMethod.PATCH, '/')


def test_register_raises_for_duplicate_route_with_same_http_method():
    router = Router()
    router.register(
        http.HTTPMethod.GET,
        '/items',
        (ExampleController, 'first'),
    )

    with pytest.raises(DuplicatedRouteException):
        router.register(
            http.HTTPMethod.GET,
            '/items',
            (ExampleController, 'second'),
        )


def test_register_raises_for_duplicate_route_from_another_controller():
    class OtherController:
        pass

    router = Router()
    router.register(
        http.HTTPMethod.GET,
        '/items',
        (ExampleController, 'show'),
    )

    with pytest.raises(DuplicatedRouteException):
        router.register(
            http.HTTPMethod.GET,
            '/items',
            (OtherController, 'show'),
        )


def test_route_rejects_unsupported_url_parameter_type():
    router = Router()
    router.register(
        http.HTTPMethod.GET,
        '/items/{item_id:decimal}',
        (ExampleController, 'show'),
    )

    with pytest.raises(
        InvalidURLParamTypeException,
        match="invalid URL param type. type_name='decimal'",
    ):
        router.compileRoutes()


def test_route_match_requires_compilation():
    route = Router.Route('/health', (ExampleController, 'check'))

    with pytest.raises(RouterException, match='route has not been compiled'):
        route.match('/health')
