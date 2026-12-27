import pytest

from dispatcher import (
    Dispatcher,
    InvalidReturnTypeException,
    MethodInvokeException,
    MethodNotExistException,
    NothingReturnTypeHintException,
)


class ExampleResult:
    def __init__(self, value: str):
        self.value = value


class ChildResult(ExampleResult):
    pass


class ExampleController:
    def __init__(self, prefix: str, *, suffix: str):
        self.prefix = prefix
        self.suffix = suffix

    def render(self, value: str) -> ExampleResult:
        return ExampleResult(f'{self.prefix}{value}{self.suffix}')

    def no_return_hint(self):
        return ExampleResult('value')

    def invalid_return_type(self) -> str:
        return 'value'

    def fail(self) -> ExampleResult:
        raise ValueError('render failed')

    def text(self, value: str) -> str:
        return value

    def child_result(self) -> ChildResult:
        return ChildResult('child')


class ArgumentController:
    def __init__(
        self,
        first='constructor-first-default',
        second='constructor-second-default',
    ):
        self.first = first
        self.second = second

    def combine(
        self, first='method-first-default', second='method-second-default'
    ) -> ExampleResult:
        return ExampleResult(f'{self.first}|{self.second}|{first}|{second}')


class RequiredArgumentsController:
    def __init__(self, first, second):
        self.first = first
        self.second = second

    def combine(self, first, second) -> ExampleResult:
        return ExampleResult(f'{first}|{second}')


def test_dispatcher_instantiates_class_and_invokes_method():
    dispatcher = Dispatcher(ExampleController, 'hello ', suffix='!')

    result = dispatcher.invokeMethod('render', ExampleResult, 'world')

    assert isinstance(result, ExampleResult)
    assert result.value == 'hello world!'


@pytest.mark.parametrize(
    ('args', 'kwargs', 'expected'),
    [
        (
            (),
            {},
            ('constructor-first-default', 'constructor-second-default'),
        ),
        (('first-pos', 'second-pos'), {}, ('first-pos', 'second-pos')),
        (
            (),
            {'first': 'first-kw', 'second': 'second-kw'},
            ('first-kw', 'second-kw'),
        ),
        (('first-pos',), {'second': 'second-kw'}, ('first-pos', 'second-kw')),
    ],
    ids=['neither', 'args-only', 'kwargs-only', 'both'],
)
def test_dispatcher_forwards_constructor_args_and_kwargs(args, kwargs, expected):
    dispatcher = Dispatcher(ArgumentController, *args, **kwargs)

    result = dispatcher.invokeMethod('combine', ExampleResult)

    assert result.value == '|'.join(
        (*expected, 'method-first-default', 'method-second-default')
    )


@pytest.mark.parametrize(
    ('args', 'kwargs', 'expected'),
    [
        ((), {}, ('method-first-default', 'method-second-default')),
        (('first-pos', 'second-pos'), {}, ('first-pos', 'second-pos')),
        (
            (),
            {'first': 'first-kw', 'second': 'second-kw'},
            ('first-kw', 'second-kw'),
        ),
        (('first-pos',), {'second': 'second-kw'}, ('first-pos', 'second-kw')),
    ],
    ids=['neither', 'args-only', 'kwargs-only', 'both'],
)
def test_invoke_method_forwards_args_and_kwargs(args, kwargs, expected):
    dispatcher = Dispatcher(ArgumentController)

    result = dispatcher.invokeMethod('combine', ExampleResult, *args, **kwargs)

    assert result.value == '|'.join(
        ('constructor-first-default', 'constructor-second-default', *expected)
    )


def test_constructor_and_method_accept_kwargs_in_different_orders():
    dispatcher = Dispatcher(
        ArgumentController, second='constructor-second', first='constructor-first'
    )

    result = dispatcher.invokeMethod(
        'combine',
        ExampleResult,
        second='method-second',
        first='method-first',
    )

    assert result.value == (
        'constructor-first|constructor-second|method-first|method-second'
    )


def test_constructor_rejects_missing_or_duplicate_arguments():
    with pytest.raises(TypeError):
        Dispatcher(RequiredArgumentsController, 'first')

    with pytest.raises(TypeError):
        Dispatcher(
            RequiredArgumentsController,
            'positional-first',
            first='keyword-first',
            second='second',
        )


@pytest.mark.parametrize(
    ('args', 'kwargs'),
    [
        (('first',), {}),
        (('positional-first',), {'first': 'keyword-first', 'second': 'second'}),
    ],
    ids=['missing-required-argument', 'duplicate-positional-and-keyword-argument'],
)
def test_invoke_method_wraps_missing_or_duplicate_argument_errors(args, kwargs):
    dispatcher = Dispatcher(
        RequiredArgumentsController, 'ctor-first', 'ctor-second'
    )

    with pytest.raises(MethodInvokeException) as exc_info:
        dispatcher.invokeMethod('combine', ExampleResult, *args, **kwargs)

    assert isinstance(exc_info.value.__cause__, TypeError)


def test_invoke_method_raises_when_method_does_not_exist():
    dispatcher = Dispatcher(ExampleController, 'hello ', suffix='!')

    with pytest.raises(MethodNotExistException):
        dispatcher.invokeMethod('missing', ExampleResult)


def test_invoke_method_raises_when_return_type_hint_is_missing():
    dispatcher = Dispatcher(ExampleController, 'hello ', suffix='!')

    with pytest.raises(NothingReturnTypeHintException):
        dispatcher.invokeMethod('no_return_hint', ExampleResult)


def test_invoke_method_raises_when_return_type_is_incompatible():
    dispatcher = Dispatcher(ExampleController, 'hello ', suffix='!')

    with pytest.raises(InvalidReturnTypeException):
        dispatcher.invokeMethod('invalid_return_type', ExampleResult)


def test_invoke_method_wraps_method_exception():
    dispatcher = Dispatcher(ExampleController, 'hello ', suffix='!')

    with pytest.raises(MethodInvokeException, match='render failed'):
        dispatcher.invokeMethod('fail', ExampleResult)


def test_invoke_method_accepts_builtin_return_type():
    dispatcher = Dispatcher(ExampleController, 'hello ', suffix='!')

    result = dispatcher.invokeMethod('text', str, 'returned text')

    assert result == 'returned text'


def test_invoke_method_accepts_return_type_subclass():
    dispatcher = Dispatcher(ExampleController, 'hello ', suffix='!')

    result = dispatcher.invokeMethod('child_result', ExampleResult)

    assert isinstance(result, ChildResult)
    assert result.value == 'child'


def test_invoke_method_rejects_incompatible_expected_return_type():
    dispatcher = Dispatcher(ExampleController, 'hello ', suffix='!')

    with pytest.raises(InvalidReturnTypeException):
        dispatcher.invokeMethod('text', ExampleResult, 'returned text')
