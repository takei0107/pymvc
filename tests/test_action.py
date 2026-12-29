import http
import io

import pytest

from pymvc import (
    Action,
    ActionException,
    ActionParams,
    ActionResult,
    Dispatcher,
    DispatcherHolder,
    DispatcherNotRegisteredException,
    MethodInvokeException,
    Router,
    args_attributes,
)


class Request:
    pass


class Headers:
    pass


class UnsupportedArgs:
    pass


class Result(ActionResult):
    def __init__(self, value: object):
        self.value = value

    def toReader(self) -> tuple[io.RawIOBase, int]:
        reader = io.BytesIO(str(self.value).encode())
        return reader, len(str(self.value))

    @property
    def contentType(self) -> str:
        return 'text/plain'


class SampleController:
    def plain(self) -> Result:
        return Result('plain')

    def with_url(self, item_id: int) -> Result:
        return Result(item_id)

    @args_attributes('request', Request)
    def with_request(self, request: Request) -> Result:
        return Result(request)

    @args_attributes('decorated_name', Request)
    def with_mismatched_decorator_name(self, actual_name: Request) -> Result:
        return Result(actual_name)

    @args_attributes('request', Request)
    @args_attributes('headers', Headers)
    def with_request_and_headers(
        self, request: Request, headers: Headers, item_id: int
    ) -> Result:
        return Result((request, headers, item_id))

    @args_attributes('value', Request)
    def url_overrides_injected_value(self, value: object) -> Result:
        return Result(value)

    @args_attributes('unsupported', UnsupportedArgs)
    def with_unsupported_args(self, unsupported: UnsupportedArgs) -> Result:
        return Result(unsupported)

    def needs_two_args(self, first: str, second: str) -> Result:
        return Result((first, second))


class MappingActionParams(ActionParams):
    def __init__(self, mapping: dict[type, object]):
        self.mapping = mapping

    def getSupportedArgsObject(self, arg_type: type):
        return self.mapping.get(arg_type)


def make_action(
    method_name: str,
    path: str = '/action',
    action_params: ActionParams | None = None,
    controller: type = SampleController,
    req_path: str | None = None,
) -> Action:
    router = Router()
    router.register(http.HTTPMethod.GET, path, (controller, method_name))
    router.compileRoutes()
    selected_route = router.resolve(
        http.HTTPMethod.GET, req_path if req_path is not None else path
    )
    return Action(selected_route, action_params or MappingActionParams({}))


def make_dispatcher_holder(
    controller: type = SampleController,
) -> DispatcherHolder:
    holder = DispatcherHolder()
    holder.addDispatcher(controller, Dispatcher(controller))
    return holder


def test_args_attributes_decorator_attaches_argument_metadata():
    @args_attributes('request', Request)
    @args_attributes('headers', Headers)
    def endpoint(request, headers):
        return request, headers

    assert endpoint._args_attributes == {
        'headers': Headers,
        'request': Request,
    }


def test_action_dispatches_method_without_arguments():
    action = make_action('plain')

    result = action.dispatch(make_dispatcher_holder())

    assert isinstance(result, Result)
    assert result.value == 'plain'


def test_action_dispatches_url_params_as_method_arguments():
    action = make_action(
        'with_url', '/action/{item_id:int}', req_path='/action/42'
    )

    result = action.dispatch(make_dispatcher_holder())

    assert result.value == 42


def test_action_dispatches_decorated_supported_argument():
    request = Request()
    action = make_action(
        'with_request', action_params=MappingActionParams({Request: request})
    )

    result = action.dispatch(make_dispatcher_holder())

    assert result.value is request


def test_action_dispatches_multiple_decorated_arguments_with_url_params():
    request = Request()
    headers = Headers()
    router = Router()
    router.register(
        http.HTTPMethod.GET,
        '/action/{item_id:int}',
        (SampleController, 'with_request_and_headers'),
    )
    router.compileRoutes()
    action = Action(
        router.resolve(http.HTTPMethod.GET, '/action/7'),
        MappingActionParams({Request: request, Headers: headers}),
    )

    result = action.dispatch(make_dispatcher_holder())

    assert result.value == (request, headers, 7)


def test_url_params_override_injected_values_with_the_same_name():
    request = Request()
    router = Router()
    router.register(
        http.HTTPMethod.GET,
        '/action/{value}',
        (SampleController, 'url_overrides_injected_value'),
    )
    router.compileRoutes()
    action = Action(
        router.resolve(http.HTTPMethod.GET, '/action/from-url'),
        MappingActionParams({Request: request}),
    )

    result = action.dispatch(make_dispatcher_holder())

    assert result.value == 'from-url'


def test_action_dispatch_raises_for_unsupported_argument_type():
    action = make_action('with_unsupported_args')

    with pytest.raises(Action.UnsupportedActionArgsTypeException):
        action.dispatch(make_dispatcher_holder())


def test_action_dispatch_raises_when_method_does_not_exist():
    action = make_action('missing')

    with pytest.raises(ActionException, match='does not have method'):
        action.dispatch(make_dispatcher_holder())


def test_action_dispatch_raises_when_dispatcher_is_not_registered():
    action = make_action('plain')

    with pytest.raises(DispatcherNotRegisteredException):
        action.dispatch(DispatcherHolder())


def test_action_dispatch_wraps_decorator_arg_missing_from_method_signature():
    request = Request()
    action = make_action(
        'with_mismatched_decorator_name',
        action_params=MappingActionParams({Request: request}),
    )

    with pytest.raises(
        MethodInvokeException, match='unexpected keyword argument'
    ):
        action.dispatch(make_dispatcher_holder())


def test_action_dispatch_wraps_unprovided_non_url_method_argument():
    action = make_action('needs_two_args')

    with pytest.raises(
        MethodInvokeException, match='missing .* required positional argument'
    ):
        action.dispatch(make_dispatcher_holder())


def test_action_dispatch_wraps_invalid_method_arguments():
    action = make_action('needs_two_args')

    with pytest.raises(MethodInvokeException):
        action.dispatch(make_dispatcher_holder())


def test_action_params_base_method_is_not_implemented():
    with pytest.raises(NotImplementedError):
        ActionParams().getSupportedArgsObject(Request)


def test_action_result_base_methods_are_not_implemented():
    result = ActionResult()

    with pytest.raises(NotImplementedError):
        result.toReader()
    with pytest.raises(NotImplementedError):
        _ = result.contentType
