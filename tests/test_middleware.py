import pytest

from pymvc import Middleware


class RecordingMiddleware(Middleware):
    def __init__(self, name: str, calls: list[str]):
        self.name = name
        self.calls = calls

    def apply(self, req, next):
        self.calls.append(f'{self.name} before')
        response = next()
        self.calls.append(f'{self.name} after')
        return response


class RaisingMiddleware(Middleware):
    def __init__(self, name: str, calls: list[str]):
        self.name = name
        self.calls = calls

    def apply(self, req, next):
        self.calls.append(f'{self.name} before')
        raise RuntimeError(f'{self.name} failed')


def test_chain_runs_middleware_in_order_and_unwinds_in_reverse():
    calls: list[str] = []
    response = object()
    chain = Middleware.Chain()
    chain.append(RecordingMiddleware('Middleware1', calls))
    chain.append(RecordingMiddleware('Middleware2', calls))
    chain.append(RecordingMiddleware('Middleware3', calls))

    def finish(req):
        calls.append('request handler')
        return response

    result = chain.sequence(object(), finish)

    assert calls == [
        'Middleware1 before',
        'Middleware2 before',
        'Middleware3 before',
        'request handler',
        'Middleware3 after',
        'Middleware2 after',
        'Middleware1 after',
    ]
    assert result is response


def test_middleware_exception_skips_later_middleware_and_request_handler():
    calls: list[str] = []
    chain = Middleware.Chain()
    chain.append(RecordingMiddleware('Middleware1', calls))
    chain.append(RaisingMiddleware('Middleware2', calls))
    chain.append(RecordingMiddleware('Middleware3', calls))

    def finish(req):
        calls.append('request handler')
        return object()

    with pytest.raises(RuntimeError, match='Middleware2 failed'):
        chain.sequence(object(), finish)

    assert calls == ['Middleware1 before', 'Middleware2 before']


def test_request_handler_exception_skips_middleware_after_processing():
    calls: list[str] = []
    chain = Middleware.Chain()
    chain.append(RecordingMiddleware('Middleware1', calls))
    chain.append(RecordingMiddleware('Middleware2', calls))
    chain.append(RecordingMiddleware('Middleware3', calls))

    def finish(req):
        calls.append('request handler')
        raise RuntimeError('request handler failed')

    with pytest.raises(RuntimeError, match='request handler failed'):
        chain.sequence(object(), finish)

    assert calls == [
        'Middleware1 before',
        'Middleware2 before',
        'Middleware3 before',
        'request handler',
    ]
