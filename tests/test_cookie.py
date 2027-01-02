from http.cookies import Morsel
from types import SimpleNamespace

import pytest

import pymvc.cookie as cookie_module
from pymvc.cookie import Cookie, CookieBuilder, CookieHolder, SameSite


def test_cookie_builder_builds_cookie_with_configured_attributes():
    cookie = (
        CookieBuilder('session', 'abc123')
        .expires('Wed, 21 Oct 2030 07:28:00 GMT')
        .path('/')
        .comment('session cookie')
        .domain('example.test')
        .max_age('3600')
        .secure(False)
        .version('1')
        .httponly(False)
        .build()
    )
    morsel = cookie['session']

    assert isinstance(cookie, Cookie)
    assert morsel.key == 'session'
    assert morsel.value == 'abc123'
    assert morsel['expires'] == 'Wed, 21 Oct 2030 07:28:00 GMT'
    assert morsel['path'] == '/'
    assert morsel['comment'] == 'session cookie'
    assert morsel['domain'] == 'example.test'
    assert morsel['max-age'] == '3600'
    assert morsel['secure'] is False
    assert morsel['version'] == '1'
    assert morsel['httponly'] is False
    assert cookie.output() == (
        'Set-Cookie: session=abc123; Comment="session cookie"; '
        'Domain=example.test; expires=Wed, 21 Oct 2030 07:28:00 GMT; '
        'Max-Age=3600; Path=/; Version=1'
    )


def test_cookie_builder_uses_expected_default_attributes():
    cookie = CookieBuilder('session', 'abc123').build()
    morsel = cookie['session']

    assert morsel['secure'] is True
    assert morsel['httponly'] is True
    assert morsel['path'] == ''
    assert morsel['domain'] == ''
    assert morsel['max-age'] == ''
    assert cookie.output() == 'Set-Cookie: session=abc123; HttpOnly; Secure'


def test_cookie_output_returns_expected_set_cookie_header():
    cookie = CookieBuilder('session', 'abc123').path('/').build()

    assert cookie.output() == 'Set-Cookie: session=abc123; HttpOnly; Path=/; Secure'


def test_cookie_to_set_cookie_header_returns_name_value_and_attributes():
    cookie = (
        CookieBuilder('session', 'abc123')
        .path('/')
        .domain('example.test')
        .secure(True)
        .httponly(False)
        .build()
    )

    assert cookie.toSetCookieHeader() == (
        'Set-Cookie',
        'session=abc123',
        {
            'path': '/',
            'domain': 'example.test',
            'secure': None,
        },
    )


def test_cookie_holder_iterates_over_appended_cookies():
    holder = CookieHolder()
    first = Cookie('first', 'one')
    second = Cookie('second', 'two')

    holder.append(first)
    holder.append(second)

    assert list(holder) == [first, second]


def test_get_attrs_returns_non_empty_strings_and_true_flags_as_none():
    cookie = (
        CookieBuilder('session', 'abc123')
        .expires('Wed, 21 Oct 2030 07:28:00 GMT')
        .path('/')
        .domain('example.test')
        .max_age('3600')
        .secure(True)
        .httponly(True)
        .version('1')
        .comment('')
        .build()
    )

    assert cookie.getAttrs() == {
        'expires': 'Wed, 21 Oct 2030 07:28:00 GMT',
        'path': '/',
        'domain': 'example.test',
        'max-age': '3600',
        'secure': None,
        'httponly': None,
        'version': '1',
    }


def test_get_attrs_omits_empty_strings_and_false_flags():
    cookie = (
        CookieBuilder('session', 'abc123')
        .expires('')
        .path('')
        .domain('')
        .max_age('')
        .secure(False)
        .httponly(False)
        .version('')
        .comment('')
        .build()
    )

    assert cookie.getAttrs() == {}


def test_cookie_sets_samesite_when_runtime_supports_it(monkeypatch):
    monkeypatch.setattr(
        cookie_module, 'sys', SimpleNamespace(version_info=(3, 8))
    )

    morsel = (
        CookieBuilder('session', 'abc123')
        .samesite(SameSite.LAX)
        .build()['session']
    )

    assert morsel['samesite'] == 'Lax'

    assert cookie_module.Cookie('sid', 'x', samesite=SameSite.LAX).getAttrs() == {
        'secure': None,
        'httponly': None,
        'samesite': None,
    }


def test_cookie_skips_samesite_before_python_38(monkeypatch):
    monkeypatch.setattr(
        cookie_module, 'sys', SimpleNamespace(version_info=(3, 7))
    )

    morsel = (
        CookieBuilder('session', 'abc123')
        .samesite(SameSite.LAX)
        .build()['session']
    )

    assert morsel['samesite'] == ''

    assert cookie_module.Cookie('sid', 'x', samesite=SameSite.LAX).getAttrs() == {
        'secure': None,
        'httponly': None,
    }


def test_cookie_sets_partitioned_when_runtime_supports_it(monkeypatch):
    monkeypatch.setattr(
        cookie_module, 'sys', SimpleNamespace(version_info=(3, 14))
    )
    monkeypatch.setitem(Morsel._reserved, 'partitioned', 'Partitioned')

    morsel = CookieBuilder('session', 'abc123').partitioned(True).build()[
        'session'
    ]

    assert morsel['partitioned'] is True

    assert (
        CookieBuilder('sid', 'x').partitioned(True).build().getAttrs()
        == {'secure': None, 'httponly': None, 'partitioned': None}
    )


@pytest.mark.parametrize('version_info', [(3, 8), (3, 13)])
def test_cookie_skips_partitioned_before_python_314(monkeypatch, version_info):
    monkeypatch.setattr(
        cookie_module, 'sys', SimpleNamespace(version_info=version_info)
    )

    morsel = CookieBuilder('session', 'abc123').partitioned(True).build()[
        'session'
    ]

    assert 'partitioned' not in morsel
    assert 'partitioned' not in (
        CookieBuilder('sid', 'x').partitioned(True).build().getAttrs()
    )

