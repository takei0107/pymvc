import http
import io

import pytest

from pymvc import (
    HTTPRequest,
    PyMVCHTTPDataType,
    PyMVCHTTPRequest,
)
from pymvc.session import UnhandledSessionException


class DuplicateHeaders(dict):
    def __init__(self, entries):
        super().__init__(entries)
        self.__entries = entries

    def items(self):
        return self.__entries


def test_http_request_properties_match_url_and_client_address():
    request = HTTPRequest(
        'https://example.test/catalog/books?tag=python&tag=web#results',
        method=http.HTTPMethod.POST,
        client_address=('192.0.2.10', 4321),
    )

    assert request.path == '/catalog/books'
    assert request.scheme == 'https'
    assert request.query_raw == 'tag=python&tag=web'
    assert request.queries == {'tag': ['python', 'web']}
    assert request.fragment_part == 'results'
    assert request.client_host == '192.0.2.10'
    assert request.client_port == 4321
    assert request.get_method() == http.HTTPMethod.POST.name


def test_http_request_without_query_has_empty_query_properties():
    request = HTTPRequest(
        'https://example.test/catalog/books#details',
        method=http.HTTPMethod.GET,
    )

    assert request.path == '/catalog/books'
    assert request.query_raw == ''
    assert request.queries == {}
    assert request.fragment_part == 'details'
    assert request.client_host is None
    assert request.client_port is None


def test_http_request_decodes_url_encoded_query_parameters():
    request = HTTPRequest(
        'https://example.test/search?q=hello%20world&name=%E9%9B%AA&tag=a+b',
        method=http.HTTPMethod.GET,
    )

    assert request.query_raw == 'q=hello%20world&name=%E9%9B%AA&tag=a+b'
    assert request.queries == {
        'q': ['hello world'],
        'name': ['雪'],
        'tag': ['a b'],
    }


def test_http_request_decodes_double_encoded_query_parameter_once():
    request = HTTPRequest(
        'https://example.test/search?q=hello%2520world&name=%25E9%259B%25AA',
        method=http.HTTPMethod.GET,
    )

    assert request.queries == {
        'q': ['hello%20world'],
        'name': ['%E9%9B%AA'],
    }


def test_http_request_keeps_path_and_fragment_url_encoded():
    request = HTTPRequest(
        'https://example.test/items/%E9%9B%AA%2520x?mode=edit#section%20one',
        method=http.HTTPMethod.GET,
    )

    assert request.path == '/items/%E9%9B%AA%2520x'
    assert request.fragment_part == 'section%20one'


@pytest.mark.parametrize(
    ('path', 'fragment', 'decoded_path', 'decoded_fragment'),
    [
        ('/items/plain-text', 'section-one', '/items/plain-text', 'section-one'),
        ('/items/%E9%9B%AA%20x', 'section%20one', '/items/雪 x', 'section one'),
        (
            '/items/%25E9%259B%25AA%2520x',
            'section%2520one',
            '/items/%E9%9B%AA%20x',
            'section%20one',
        ),
    ],
    ids=['unencoded', 'encoded', 'double-encoded'],
)
def test_http_request_decoded_path_and_fragment_accessors(
    path, fragment, decoded_path, decoded_fragment
):
    request = HTTPRequest(
        f'https://example.test{path}#' + fragment,
        method=http.HTTPMethod.GET,
    )

    assert request.decoded_path == decoded_path
    assert request.decoded_fragment_part == decoded_fragment


def test_http_request_get_header_accepts_single_word_header_name():
    request = HTTPRequest(
        'http://example.test/resource',
        method=http.HTTPMethod.GET,
        headers={'Allow': 'GET, POST'},
    )

    assert request.get_header('Allow') == 'GET, POST'


def test_http_request_get_header_accepts_hyphenated_header_name_variants():
    request = HTTPRequest(
        'http://example.test/resource',
        method=http.HTTPMethod.GET,
        headers={'Content-Type': 'application/json'},
    )

    assert request.get_header('Content-Type') == 'application/json'
    assert request.get_header('Content-type') == 'application/json'


def test_http_request_get_header_returns_values_for_multiple_headers_or_none():
    request = HTTPRequest(
        'http://example.test/resource',
        method=http.HTTPMethod.GET,
        headers={
            'Allow': 'GET, POST',
            'Content-Type': 'text/plain',
            'X-Request-Id': 'request-123',
        },
    )

    assert request.get_header('Allow') == 'GET, POST'
    assert request.get_header('Content-Type') == 'text/plain'
    assert request.get_header('X-Request-Id') == 'request-123'
    assert request.get_header('Authorization') is None


def test_http_request_joins_duplicate_header_values_in_input_order():
    request = HTTPRequest(
        'http://example.test/resource',
        method=http.HTTPMethod.GET,
        headers=DuplicateHeaders(
            [
                ('X-Trace', 'first'),
                ('Accept', 'application/json'),
                ('X-Trace', 'second'),
                ('X-Trace', 'first'),
            ]
        ),
    )

    assert request.get_header('X-Trace') == 'first; second; first'
    assert request.get_header('Accept') == 'application/json'


def test_pymvc_http_request_exposes_inherited_properties_and_body_properties():
    request = PyMVCHTTPRequest(
        'http://example.test/form?mode=edit#main',
        method=http.HTTPMethod.POST,
        client_address=('198.51.100.7', 8080),
        content_length=0,
    )

    assert request.decoded_path == '/form'
    assert request.scheme == 'http'
    assert request.query_raw == 'mode=edit'
    assert request.queries == {'mode': ['edit']}
    assert request.fragment_part == 'main'
    assert request.client_host == '198.51.100.7'
    assert request.client_port == 8080
    assert request.get_method() == http.HTTPMethod.POST.name
    assert request.forms is None
    assert request.content_length == 0


def test_get_session_cookies_returns_none_when_cookie_header_is_missing():
    request = PyMVCHTTPRequest(
        'http://example.test/resource', method=http.HTTPMethod.GET
    )

    assert request.getSessionCookies(['session_id']) is None


def test_get_session_cookies_returns_matching_name_value_pairs():
    request = PyMVCHTTPRequest(
        'http://example.test/resource',
        method=http.HTTPMethod.GET,
        headers={
            'Cookie': 'other=value; session_id=abc123; auth=token; '
            'session_id=next-id'
        },
    )

    assert request.getSessionCookies(['session_id', 'auth']) == [
        ('session_id', 'abc123'),
        ('auth', 'token'),
        ('session_id', 'next-id'),
    ]


@pytest.mark.parametrize(
    ('cookie_header', 'expected'),
    [
        ('session_id=', [('session_id', '')]),
        ('session_id', [('session_id', '')]),
        (
            'session_id=; auth; session_id=abc',
            [('session_id', ''), ('auth', ''), ('session_id', 'abc')],
        ),
    ],
)
def test_get_session_cookies_returns_empty_value_when_equals_value_is_missing(
    cookie_header, expected
):
    request = PyMVCHTTPRequest(
        'http://example.test/resource',
        method=http.HTTPMethod.GET,
        headers={'Cookie': cookie_header},
    )

    assert request.getSessionCookies(['session_id', 'auth']) == expected


@pytest.mark.parametrize(
    'session_operation',
    ['getSession', 'regenerateSession', 'invalidateSession'],
)
def test_session_operations_raise_when_context_is_not_set(session_operation):
    request = PyMVCHTTPRequest(
        'http://example.test/resource', method=http.HTTPMethod.GET
    )

    with pytest.raises(
        UnhandledSessionException,
        match='session operation is not permitted',
    ):
        getattr(request, session_operation)()


@pytest.mark.parametrize(
    ('data_type', 'data_factory'),
    [
        (PyMVCHTTPDataType.BYTES, lambda body: body),
        (PyMVCHTTPDataType.BYTESLIKE, lambda body: bytearray(body)),
        (PyMVCHTTPDataType.FILELIKE, lambda body: io.BytesIO(body)),
    ],
    ids=['bytes', 'byteslike', 'filelike'],
)
def test_form_urlencoded_body_is_parsed_for_supported_data_types(
    data_type, data_factory
):
    body = b'name=alice&tag=python&tag=web'
    request = PyMVCHTTPRequest(
        'http://example.test/form',
        data_type=data_type,
        data=data_factory(body),
        headers={'Content-Type': 'application/x-www-form-urlencoded'},
        method=http.HTTPMethod.POST,
        content_length=len(body),
    )

    assert request.forms == {
        'name': ['alice'],
        'tag': ['python', 'web'],
    }
    assert request.content_length == len(body)


def test_form_urlencoded_body_decodes_percent_encoded_values():
    body = 'name=Ada%20Lovelace&city=Tokyo+Japan&q=%E6%9D%B1%E4%BA%AC'.encode(
        'ascii'
    )
    request = PyMVCHTTPRequest(
        'http://example.test/form',
        data_type=PyMVCHTTPDataType.BYTES,
        data=body,
        headers={'Content-Type': 'application/x-www-form-urlencoded'},
        method=http.HTTPMethod.POST,
        content_length=len(body),
    )

    assert request.forms == {
        'name': ['Ada Lovelace'],
        'city': ['Tokyo Japan'],
        'q': ['東京'],
    }


def test_form_urlencoded_body_decodes_double_encoded_values_once():
    body = b'q=hello%2520world&name=%25E9%259B%25AA'
    request = PyMVCHTTPRequest(
        'http://example.test/form',
        data_type=PyMVCHTTPDataType.BYTES,
        data=body,
        headers={'Content-Type': 'application/x-www-form-urlencoded'},
        method=http.HTTPMethod.POST,
        content_length=len(body),
    )

    assert request.forms == {
        'q': ['hello%20world'],
        'name': ['%E9%9B%AA'],
    }


def test_form_urlencoded_body_rejects_unsupported_data_type():
    body = b'name=alice'

    with pytest.raises(
        PyMVCHTTPRequest.ParseRequestBodyException,
        match='type error has occured',
    ) as exc_info:
        PyMVCHTTPRequest(
            'http://example.test/form',
            data_type=object(),
            data=body,
            headers={'Content-Type': 'application/x-www-form-urlencoded'},
            method=http.HTTPMethod.POST,
            content_length=len(body),
        )

    assert isinstance(exc_info.value.__cause__, TypeError)
    assert str(exc_info.value.__cause__) == 'unexpected RequestDataType'


def test_form_urlencoded_body_rejects_invalid_utf8():
    body = b'name=\xff'

    with pytest.raises(PyMVCHTTPRequest.ParseRequestBodyException) as exc_info:
        PyMVCHTTPRequest(
            'http://example.test/form',
            data_type=PyMVCHTTPDataType.BYTES,
            data=body,
            headers={'Content-Type': 'application/x-www-form-urlencoded'},
            method=http.HTTPMethod.POST,
            content_length=len(body),
        )

    assert isinstance(exc_info.value.__cause__, UnicodeDecodeError)
