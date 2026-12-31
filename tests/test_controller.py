import http

import pytest

from pymvc import (
    ControllerActionParams,
    CookieHolder,
    DuplicatedPathMappingException,
    Headers,
    NotControllableHTTPMethodExcption,
    PyMVCHTTPRequest,
    controller,
    delete,
    get,
    post,
    put,
)


class SpecializedRequest(PyMVCHTTPRequest):
    pass


@pytest.mark.parametrize(
    ('route_decorator', 'expected_method'),
    [
        (get, http.HTTPMethod.GET),
        (post, http.HTTPMethod.POST),
        (put, http.HTTPMethod.PUT),
        (delete, http.HTTPMethod.DELETE),
    ],
)
def test_http_method_decorator_registers_route_metadata(
    route_decorator, expected_method
):
    @route_decorator('/items')
    def endpoint():
        pass

    assert endpoint._route == {
        'path': '/items',
        'http_method': expected_method,
    }


def test_controller_aggregates_routes_by_http_method_and_adds_base_path():
    @controller('/api')
    class ItemController:
        @get('/items')
        def list_items(self):
            pass

        @post('/items')
        def create_item(self):
            pass

        @put('/items/{item_id}')
        def update_item(self):
            pass

        @delete('/items/{item_id}')
        def delete_item(self):
            pass

    assert ItemController._get_routes() == {
        http.HTTPMethod.GET: {
            '/api/items': (ItemController, 'list_items'),
        },
        http.HTTPMethod.POST: {
            '/api/items': (ItemController, 'create_item'),
        },
        http.HTTPMethod.PUT: {
            '/api/items/{item_id}': (ItemController, 'update_item'),
        },
        http.HTTPMethod.DELETE: {
            '/api/items/{item_id}': (ItemController, 'delete_item'),
        },
    }


def test_controller_rejects_route_with_unsupported_http_method():
    class InvalidController:
        @get('/items')
        def list_items(self):
            pass

    InvalidController.list_items._route['http_method'] = http.HTTPMethod.PATCH
    InvalidController = controller('/api')(InvalidController)

    with pytest.raises(NotControllableHTTPMethodExcption):
        InvalidController._get_routes()


def test_controller_rejects_duplicate_path_for_same_http_method():
    @controller('/api')
    class DuplicatePathController:
        @get('/items')
        def list_items(self):
            pass

        @get('/items')
        def search_items(self):
            pass

    with pytest.raises(DuplicatedPathMappingException):
        DuplicatePathController._get_routes()


def test_controller_action_params_returns_request_for_base_and_subclass_types():
    request = SpecializedRequest(
        'http://example.test/items',
        method=http.HTTPMethod.GET,
        sess_ctx=None,
    )
    cookie_holder = CookieHolder()
    action_params = ControllerActionParams(request, Headers(), cookie_holder)

    assert action_params.getSupportedArgsObject(PyMVCHTTPRequest) is request
    assert action_params.getSupportedArgsObject(SpecializedRequest) is request


def test_controller_action_params_returns_headers_for_headers_type():
    request = PyMVCHTTPRequest(
        'http://example.test/items',
        method=http.HTTPMethod.GET,
        sess_ctx=None,
    )
    headers = Headers()
    cookie_holder = CookieHolder()
    action_params = ControllerActionParams(request, headers, cookie_holder)

    assert action_params.getSupportedArgsObject(Headers) is headers
    assert action_params.getSupportedArgsObject(CookieHolder) is cookie_holder


@pytest.mark.parametrize('unsupported_type', [str, int])
def test_controller_action_params_returns_none_for_unsupported_type(
    unsupported_type,
):
    request = PyMVCHTTPRequest(
        'http://example.test/items',
        method=http.HTTPMethod.GET,
        sess_ctx=None,
    )
    action_params = ControllerActionParams(
        request, Headers(), CookieHolder()
    )

    assert action_params.getSupportedArgsObject(unsupported_type) is None
