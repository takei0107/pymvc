from collections import Counter

from pymvc import Headers


def normalize_items(items):
    return Counter(
        (key, value, tuple(sorted(params.items())))
        for key, (value, params) in items
    )


def test_entry_properties_return_key_value_and_params():
    params = {'path': '/', 'secure': 'true'}
    entry = Headers.Entry('Set-Cookie', 'session=abc', params)

    assert entry.key == 'Set-Cookie'
    assert entry.value == 'session=abc'
    assert entry.params == params


def test_entry_without_params_returns_empty_params():
    entry = Headers.Entry('Content-Type', 'text/plain')

    assert entry.params == {}


def test_entry_equality_compares_key_value_and_params():
    entry = Headers.Entry('Set-Cookie', 'session=abc', {'secure': 'true'})
    equivalent = Headers.Entry(
        'Set-Cookie', 'session=abc', {'secure': 'true'}
    )

    assert entry == equivalent
    assert entry != Headers.Entry('set-cookie', 'session=abc', {'secure': 'true'})
    assert entry != Headers.Entry('Set-Cookie', 'session=xyz', {'secure': 'true'})
    assert entry != Headers.Entry('Set-Cookie', 'session=abc', {'secure': 'false'})
    assert entry != object()


def test_equal_entries_have_equal_hashes():
    entry = Headers.Entry(
        'Set-Cookie', 'session=abc', {'secure': 'true', 'path': '/'}
    )
    equivalent = Headers.Entry(
        'Set-Cookie', 'session=abc', {'path': '/', 'secure': 'true'}
    )

    assert entry == equivalent
    assert hash(entry) == hash(equivalent)


def test_headers_add_and_public_accessors_return_all_entries():
    headers = Headers()
    headers.add('Content-Type', 'text/plain')
    headers.add('Cache-Control', 'no-cache', {'max-age': '0'})

    assert Counter(headers.keys()) == Counter(
        ['Content-Type', 'Cache-Control']
    )
    assert normalize_items(headers.items()) == normalize_items(
        [
            ('Content-Type', ('text/plain', {})),
            ('Cache-Control', ('no-cache', {'max-age': '0'})),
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
    headers.add('Set-Cookie', 'session=abc', {'path': '/'})
    headers.add('Set-Cookie', 'theme=dark', {'path': '/account'})

    assert headers.keys().count('Set-Cookie') == 2
    assert normalize_items(headers.items()) == normalize_items(
        [
            ('Set-Cookie', ('session=abc', {'path': '/'})),
            ('Set-Cookie', ('theme=dark', {'path': '/account'})),
        ]
    )
    assert Counter(value for value, _ in headers.values()) == Counter(
        ['session=abc', 'theme=dark']
    )

