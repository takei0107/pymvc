from collections import Counter

from pymvc import Headers
from pymvc.cookie import Cookie
from pymvc.pymvc import HeadersCookieAdapter


def make_params(values):
    params = Headers.Params()
    for key, value in values.items():
        params.add(key, value)
    return params


def normalize_items(items):
    return Counter(
        (key, value, tuple(sorted(params.items())))
        for key, (value, params) in items
    )


def test_params_add_and_public_accessors_return_all_parameters():
    params = Headers.Params()
    params.add('path', '/')
    params.add('secure', 'true')

    assert list(params.keys()) == ['path', 'secure']
    assert list(params.values()) == ['/', 'true']
    assert list(params.items()) == [('path', '/'), ('secure', 'true')]


def test_params_add_keeps_none_as_a_parameter_value():
    params = Headers.Params()
    params.add('same-site', None)

    assert list(params.keys()) == ['same-site']
    assert list(params.values()) == [None]
    assert list(params.items()) == [('same-site', None)]


def test_params_equality_compares_parameter_contents():
    params = make_params({'path': '/', 'secure': 'true'})
    equivalent = make_params({'secure': 'true', 'path': '/'})

    assert params == equivalent
    assert params != make_params({'path': '/'})
    assert params != object()


def test_entry_properties_return_key_value_and_params():
    params = make_params({'path': '/', 'secure': 'true'})
    entry = Headers.Entry('Set-Cookie', 'session=abc', params)

    assert entry.key == 'Set-Cookie'
    assert entry.value == 'session=abc'
    assert entry.params == params


def test_entry_without_params_returns_empty_params():
    entry = Headers.Entry('Content-Type', 'text/plain')

    assert entry.params == Headers.Params()


def test_entry_equality_compares_key_value_and_params():
    secure_params = make_params({'secure': 'true'})
    entry = Headers.Entry('Set-Cookie', 'session=abc', secure_params)
    equivalent = Headers.Entry(
        'Set-Cookie', 'session=abc', make_params({'secure': 'true'})
    )

    assert entry == equivalent
    assert entry != Headers.Entry(
        'set-cookie', 'session=abc', make_params({'secure': 'true'})
    )
    assert entry != Headers.Entry(
        'Set-Cookie', 'session=xyz', make_params({'secure': 'true'})
    )
    assert entry != Headers.Entry(
        'Set-Cookie', 'session=abc', make_params({'secure': 'false'})
    )
    assert entry != object()


def test_equal_entries_have_equal_hashes():
    entry = Headers.Entry(
        'Set-Cookie',
        'session=abc',
        make_params({'secure': 'true', 'path': '/'}),
    )
    equivalent = Headers.Entry(
        'Set-Cookie',
        'session=abc',
        make_params({'path': '/', 'secure': 'true'}),
    )

    assert entry == equivalent
    assert hash(entry) == hash(equivalent)


def test_headers_add_and_public_accessors_return_all_entries():
    headers = Headers()
    headers.add('Content-Type', 'text/plain')
    headers.add('Cache-Control', 'no-cache', make_params({'max-age': '0'}))

    assert Counter(headers.keys()) == Counter(
        ['Content-Type', 'Cache-Control']
    )
    assert normalize_items(headers.items()) == normalize_items(
        [
            ('Content-Type', ('text/plain', Headers.Params())),
            ('Cache-Control', ('no-cache', make_params({'max-age': '0'}))),
        ]
    )
    assert Counter(
        (value, tuple(sorted(params.items())))
        for value, params in headers.values()
    ) == Counter(
        [
            ('text/plain', ()),
            ('no-cache', (('max-age', '0'),)),
        ]
    )


def test_headers_keep_multiple_values_for_the_same_key():
    headers = Headers()
    headers.add('Set-Cookie', 'session=abc', make_params({'path': '/'}))
    headers.add(
        'Set-Cookie', 'theme=dark', make_params({'path': '/account'})
    )

    assert headers.keys().count('Set-Cookie') == 2
    assert normalize_items(headers.items()) == normalize_items(
        [
            ('Set-Cookie', ('session=abc', make_params({'path': '/'}))),
            ('Set-Cookie', ('theme=dark', make_params({'path': '/account'}))),
        ]
    )
    assert Counter(value for value, _ in headers.values()) == Counter(
        ['session=abc', 'theme=dark']
    )


def test_cookie_headers_adapter_adds_set_cookie_without_attributes():
    cookie = Cookie('session', 'abc123', secure=False, httponly=False)
    headers = Headers()

    HeadersCookieAdapter(headers).addSetCookieHeader(cookie)

    assert headers.items() == [
        ('Set-Cookie', ('session=abc123', Headers.Params()))
    ]


def test_cookie_headers_adapter_adds_set_cookie_with_string_attributes():
    cookie = Cookie(
        'session',
        'abc123',
        path='/',
        domain='example.test',
        max_age='3600',
        secure=False,
        httponly=False,
    )
    headers = Headers()

    HeadersCookieAdapter(headers).addSetCookieHeader(cookie)

    entries = headers.items()
    assert len(entries) == 1
    key, (value, params) = entries[0]
    assert key == 'Set-Cookie'
    assert value == 'session=abc123'
    assert params == make_params(
        {'path': '/', 'domain': 'example.test', 'max-age': '3600'}
    )


def test_cookie_headers_adapter_adds_true_flags_as_none_params():
    cookie = Cookie('session', 'abc123', path='/')
    headers = Headers()

    HeadersCookieAdapter(headers).addSetCookieHeader(cookie)

    entries = headers.items()
    assert len(entries) == 1
    key, (value, params) = entries[0]
    assert key == 'Set-Cookie'
    assert value == 'session=abc123'
    assert params == make_params(
        {'path': '/', 'secure': None, 'httponly': None}
    )

