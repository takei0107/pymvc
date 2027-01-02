from datetime import UTC, datetime, timedelta

import pytest

import pymvc.session as session_module
from pymvc.cookie import SameSite
from pymvc.session import (
    DuplicateSessionException,
    ExpiredSessionException,
    InvalidSessionStatusException,
    MemorySessionDriver,
    Session,
    SessionConfig,
    SessionConfigValidationException,
    SessionContext,
    SessionCookie,
    SessionFacade,
    SessionManagerDivider,
    SessionNotExistException,
    SessionRule,
    SessionRulePriorities,
    SessionStatus,
    SingleProcessSessionManager,
    generate_session_id,
    validate_session_id_pattern,
)


def make_config(**overrides):
    values = {
        'priority': 0,
        'sess_id_bytes': 12,
        'sess_timeout_sec': 300,
        'cookie_name': 'session_id',
        'cookie_attr_path': '/',
        'cookie_attr_domain': 'example.test',
        'cookie_attr_max_age': '300',
        'cookie_attr_samesite': SameSite.LAX,
        'cookie_attr_secure': True,
        'cookie_attr_httponly': True,
    }
    values.update(overrides)
    return SessionConfig(**values)


def make_manager(config=None, driver=None):
    return SingleProcessSessionManager(
        config or make_config(), driver or MemorySessionDriver()
    )


def test_session_starts_new_and_manages_attributes():
    session = Session('session-1', 300)

    assert session.id == 'session-1'
    assert session.status == SessionStatus.NEW
    assert session.isInvalidated() is False
    assert session.isExpired() is False
    assert session.getAttribute('missing') is None

    session.setAttribute('user_id', 42)
    assert session.getAttribute('user_id') == 42

    session.removeAttribute('user_id')
    session.removeAttribute('missing')
    assert session.getAttribute('user_id') is None


def test_session_activation_and_invalidation_change_status_and_clear_attributes():
    session = Session('session-1', 300)
    session.setAttribute('user_id', 42)
    session.activate()

    assert session.status == SessionStatus.ACTIVE

    session.invalidate()

    assert session.status == SessionStatus.INVALIDATED
    assert session.isInvalidated() is True


@pytest.mark.parametrize(
    'operation',
    [
        lambda session: session.activate(),
        lambda session: session.setAttribute('key', 'value'),
        lambda session: session.getAttribute('key'),
        lambda session: session.removeAttribute('key'),
    ],
)
def test_invalidated_session_rejects_operations(operation):
    session = Session('session-1', 300)
    session.invalidate()

    with pytest.raises(InvalidSessionStatusException):
        operation(session)


def test_session_rejects_expired_operations():
    session = Session('expired', -1)

    assert session.isExpired() is True
    with pytest.raises(ExpiredSessionException):
        session.activate()
    with pytest.raises(ExpiredSessionException):
        session.setAttribute('key', 'value')
    with pytest.raises(ExpiredSessionException):
        session.getAttribute('key')


def test_session_invalidate_twice_raises_invalid_status_exception():
    session = Session('session-1', 300)
    session.invalidate()

    with pytest.raises(InvalidSessionStatusException):
        session.invalidate()


def test_session_config_properties_return_configured_values():
    config = make_config(cookie_attr_secure=False, cookie_attr_httponly=False)

    assert config.sess_id_bytes == 12
    assert config.sess_timeout_sec == 300
    assert config.cookie_name == 'session_id'
    assert config.cookie_attr_path == '/'
    assert config.cookie_attr_domain == 'example.test'
    assert config.cookie_attr_max_age == '300'
    assert config.cookie_attr_samesite is SameSite.LAX
    assert config.cookie_attr_secure is False
    assert config.cookie_attr_httponly is False


@pytest.mark.parametrize('nbytes', [1, 8, 32])
def test_generated_session_id_matches_supported_pattern(nbytes):
    session_id = generate_session_id(nbytes)

    assert len(session_id) == nbytes * 2
    assert validate_session_id_pattern(session_id) is True


@pytest.mark.parametrize(
    ('session_id', 'expected'),
    [
        ('012345abcdef', True),
        ('', False),
        ('012345ABCDEF', False),
        ('012345abcdefg', False),
        ('012345abcde-', False),
    ],
)
def test_validate_session_id_pattern_checks_full_hexadecimal_string(
    session_id, expected
):
    assert validate_session_id_pattern(session_id) is expected


@pytest.mark.parametrize(
    ('field', 'failure'),
    [
        ('cookie_name', 'cookie_name is empty string'),
        ('cookie_attr_path', 'cookie_attr_path is emyty string'),
    ],
)
def test_session_config_rejects_empty_required_cookie_values(field, failure):
    with pytest.raises(SessionConfigValidationException) as exc_info:
        make_config(**{field: ''})

    assert f'field={field!r}' in str(exc_info.value)
    assert f'failure={failure!r}' in str(exc_info.value)


def test_session_driver_generates_configured_length_id():
    session = make_manager().generateNewSession()

    assert len(session.id) == 24
    assert all(char in '0123456789abcdef' for char in session.id)
    assert session.status == SessionStatus.NEW


def test_session_manager_issues_cookie_with_session_and_config_values():
    manager = make_manager()
    session = Session('session-1', 300)

    cookie = manager.issueSessionCookie(session)

    assert isinstance(cookie, SessionCookie)
    assert cookie.name == 'session_id'
    assert cookie.value == 'session-1'
    assert cookie.getAttrs() == {
        'path': '/',
        'domain': 'example.test',
        'max-age': '300',
        'secure': None,
        'httponly': None,
        'samesite': None,
    }


def test_memory_driver_stores_finds_and_removes_session():
    driver = MemorySessionDriver()
    session = Session('session-1', 300)

    driver.store(session)
    assert driver.find('session-1') is session
    assert driver.find('missing') is None

    driver.remove('session-1')
    assert driver.find('session-1') is None


def test_memory_driver_rejects_duplicate_session_id():
    driver = MemorySessionDriver()
    driver.store(Session('session-1', 300))

    with pytest.raises(DuplicateSessionException):
        driver.store(Session('session-1', 300))


def test_memory_driver_update_replaces_and_invalidates_old_session():
    driver = MemorySessionDriver()
    old_session = Session('session-1', 300)
    new_session = Session('session-1', 300)
    driver.store(old_session)

    driver.update(new_session)

    assert old_session.isInvalidated() is True
    assert driver.find('session-1') is new_session


def test_memory_driver_update_and_remove_missing_session_raise():
    driver = MemorySessionDriver()
    missing_session = Session('missing', 300)

    with pytest.raises(SessionNotExistException):
        driver.update(missing_session)
    with pytest.raises(SessionNotExistException):
        driver.remove('missing')


def test_session_context_persists_new_session_when_context_exits():
    manager = make_manager()

    with SessionContext(manager, None) as context:
        session = context.getSession()
        assert session.status == SessionStatus.NEW
        session.setAttribute('user_id', 42)

    assert session.status == SessionStatus.ACTIVE
    assert manager.getSession(session.id) is session
    assert session.getAttribute('user_id') == 42


def test_session_context_issues_cookie_for_current_session():
    manager = make_manager()

    with SessionContext(manager, None) as context:
        session = context.getSession()
        cookie = context.issueSessionCookie()

    assert isinstance(cookie, SessionCookie)
    assert cookie.name == 'session_id'
    assert cookie.value == session.id
    assert cookie.getAttrs()['path'] == '/'


def test_session_context_returns_none_cookie_without_current_session():
    manager = make_manager()

    with SessionContext(manager, None) as context:
        assert context.issueSessionCookie() is None


def test_session_context_updates_existing_session_when_context_exits():
    manager = make_manager()
    session = Session('session-1', 300)
    session.activate()
    manager.addSession(session)

    with SessionContext(manager, session.id) as context:
        assert context.getSession() is session
        session.setAttribute('user_id', 42)

    assert manager.getSession(session.id) is session
    assert session.getAttribute('user_id') == 42


def test_session_context_regenerates_and_removes_invalidated_session():
    manager = make_manager()
    old_session = Session('old-session', 300)
    old_session.activate()
    manager.addSession(old_session)

    with SessionContext(manager, old_session.id) as context:
        new_session = context.getSession(regenerate=True)
        assert new_session.id != old_session.id
        assert old_session.isInvalidated() is True

    assert manager.getSession('old-session') is None
    assert manager.getSession(new_session.id) is new_session
    assert new_session.status == SessionStatus.ACTIVE


def test_session_context_regenerates_expired_session(monkeypatch):
    clock = {'now': datetime(2025, 1, 1, tzinfo=UTC)}

    class FrozenDateTime:
        @staticmethod
        def now(tz=None):
            return clock['now']

    monkeypatch.setattr(session_module, 'datetime', FrozenDateTime)
    manager = make_manager()
    old_session = Session('old-session', 5)
    old_session.activate()
    manager.addSession(old_session)
    clock['now'] += timedelta(seconds=6)

    with SessionContext(manager, old_session.id) as context:
        new_session = context.getSession()

    assert old_session.isInvalidated() is True
    assert manager.getSession('old-session') is None
    assert manager.getSession(new_session.id) is new_session
    assert new_session.status == SessionStatus.ACTIVE


def test_session_context_invalidate_removes_current_session_on_exit():
    manager = make_manager()
    session = Session('session-1', 300)
    session.activate()
    manager.addSession(session)

    with SessionContext(manager, session.id) as context:
        context.invalidateSession()

    assert manager.getSession('session-1') is None


def test_session_context_flush_failure_combines_with_body_exception():
    class FailingManager(SingleProcessSessionManager):
        def addSession(self, session):
            raise RuntimeError('store failed')

    manager = FailingManager(make_config(), MemorySessionDriver())

    with (
        pytest.raises(ExceptionGroup) as exc_info,
        SessionContext(manager, None) as context,
    ):
        context.getSession()
        raise ValueError('body failed')

    assert len(exc_info.value.exceptions) == 2
    assert isinstance(exc_info.value.exceptions[0], ValueError)
    assert isinstance(exc_info.value.exceptions[1], RuntimeError)


def test_session_rule_matches_cookie_name_and_path_scope():
    rule = SessionRule(make_config(cookie_name='AUTH', cookie_attr_path='/app'))

    assert rule.sessionName == 'AUTH'
    assert rule.sessionPath == '/app'
    assert rule.match('AUTH', '/app') is True
    assert rule.match('AUTH', '/app/') is True
    assert rule.match('AUTH', '/app/users/1') is True
    assert rule.match('auth', '/app/users/1') is False
    assert rule.match('AUTH', '/apple') is False
    assert rule.match('AUTH', '/') is False


def test_session_rules_with_same_name_and_path_compare_equal_and_hash_equal():
    first = SessionRule(make_config(cookie_name='AUTH', cookie_attr_path='/app'))
    equivalent = SessionRule(
        make_config(cookie_name='AUTH', cookie_attr_path='/app')
    )
    different_name = SessionRule(
        make_config(cookie_name='OTHER', cookie_attr_path='/app')
    )
    different_path = SessionRule(
        make_config(cookie_name='AUTH', cookie_attr_path='/other')
    )

    assert first == equivalent
    assert hash(first) == hash(equivalent)
    assert first != different_name
    assert first != different_path
    assert first != object()


def test_session_rule_priorities_returns_first_match_in_ascending_order():
    low_priority_rule = SessionRule(
        make_config(priority=20, cookie_name='AUTH', cookie_attr_path='/')
    )
    high_priority_rule = SessionRule(
        make_config(priority=5, cookie_name='AUTH', cookie_attr_path='/app')
    )
    priorities = SessionRulePriorities()
    priorities.setRule(20, low_priority_rule)
    priorities.setRule(5, high_priority_rule)

    assert priorities.matchAnyFirst('AUTH', '/app/profile') is high_priority_rule
    assert priorities.matchAnyFirst('AUTH', '/outside') is low_priority_rule
    assert priorities.matchAnyFirst('OTHER', '/app/profile') is None


def test_session_rule_priorities_replaces_rule_at_same_priority():
    old_rule = SessionRule(make_config(cookie_name='OLD'))
    new_rule = SessionRule(make_config(cookie_name='NEW'))
    priorities = SessionRulePriorities()
    priorities.setRule(0, old_rule)
    priorities.setRule(0, new_rule)

    assert priorities.matchAnyFirst('OLD', '/') is None
    assert priorities.matchAnyFirst('NEW', '/') is new_rule
    assert list(priorities.rules()) == [new_rule]


def test_session_manager_divider_resolves_by_equal_rule():
    rule = SessionRule(make_config(cookie_name='AUTH', cookie_attr_path='/app'))
    equivalent_rule = SessionRule(
        make_config(cookie_name='AUTH', cookie_attr_path='/app')
    )
    manager = make_manager()
    divider = SessionManagerDivider()
    divider.addSessionRuleAndManager(rule, manager)

    assert divider.getSessionManagerByRule(equivalent_rule) is manager
    assert divider.getSessionManagerByRule(
        SessionRule(make_config(cookie_name='OTHER'))
    ) is None


@pytest.mark.parametrize(
    ('session_id', 'expected'),
    [
        ('0123456789abcdef01234567', True),
        ('0123456789abcdef0123456g', False),
        ('0123456789abcdef0123456', False),
        ('0123456789abcdef012345678', False),
    ],
)
def test_session_rule_validates_id_pattern_and_configured_length(
    session_id, expected
):
    rule = SessionRule(make_config(sess_id_bytes=12))

    assert rule.validateSessionID(session_id) is expected


def test_session_facade_resolves_manager_and_validates_session_id():
    app_rule = SessionRule(
        make_config(priority=10, cookie_name='APPSESSID', cookie_attr_path='/app')
    )
    admin_rule = SessionRule(
        make_config(
            priority=0, cookie_name='ADMINSESSID', cookie_attr_path='/admin'
        )
    )
    app_manager = make_manager()
    admin_manager = make_manager()
    priorities = SessionRulePriorities()
    priorities.setRule(10, app_rule)
    priorities.setRule(0, admin_rule)
    divider = SessionManagerDivider()
    divider.addSessionRuleAndManager(app_rule, app_manager)
    divider.addSessionRuleAndManager(admin_rule, admin_manager)
    facade = SessionFacade(priorities, divider)

    valid_id = '0123456789abcdef01234567'
    assert facade.resolveSessionManagerAndID(
        'APPSESSID', valid_id, '/app/users'
    ) == (app_manager, valid_id)
    assert facade.resolveSessionManagerAndID(
        'ADMINSESSID', valid_id, '/admin/users'
    ) == (admin_manager, valid_id)
    assert facade.resolveSessionManagerAndID(
        'APPSESSID', 'invalid-session-id', '/app/users'
    ) == (app_manager, None)
    assert facade.resolveSessionManagerAndID(
        'APPSESSID', valid_id, '/apple'
    ) is None
    assert facade.resolveSessionManagerAndID('UNKNOWN', valid_id, '/app') is None
    assert facade.getSessionManagerByPath('/app/settings') is app_manager
    assert facade.getSessionManagerByPath('/admin/users') is admin_manager
    assert facade.getSessionManagerByPath('/unknown') is None
    assert set(facade.sessionCookieNames()) == {'APPSESSID', 'ADMINSESSID'}
