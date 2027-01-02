import enum
import re
import traceback
import typing
from abc import ABC, abstractmethod
from datetime import UTC, datetime, timedelta, timezone

from .cookie import Cookie, SameSite
from .encrypt import generate_random_hex_str

SESSION_ID_PATTERN = re.compile(r'[0-9a-f]+')


def generate_session_id(nbytes: 32) -> str:
    return generate_random_hex_str(nbytes)


def validate_session_id_pattern(session_id: str) -> bool:
    return SESSION_ID_PATTERN.fullmatch(session_id) is not None


class SessionException(Exception):
    def __init__(self, detail: str, note: str | None = None):
        super().__init__(detail)
        if note is not None:
            self.add_note(note)


class InvalidSessionStatusException(SessionException):
    def __init__(self, note: str | None = None):
        super().__init__('session is in an invalid state', note)


class ExpiredSessionException(SessionException):
    def __init__(self, note: str | None = None):
        super().__init__('session has expired', note)


class SessionStatus(enum.Flag):
    NEW = enum.auto()
    ACTIVE = enum.auto()
    INVALIDATED = enum.auto()


class Session:
    TIMEZONE: timezone = UTC

    def __init__(
        self,
        sess_id: str,
        timeout_sec: int,
    ):
        self.__id = sess_id
        self.__created_at = datetime.now(Session.TIMEZONE)
        self.__expired_at = self.__calc__expired_at(timeout_sec)
        self.__attributes: dict[str, typing.Any] = {}
        self.__status: SessionStatus = SessionStatus.NEW

    def __calc__expired_at(self, timeout_sec: int) -> datetime:
        delta = timedelta(seconds=timeout_sec)
        return self.__created_at + delta

    def activate(self):
        self.__raiseIfInvalidatedOrExpired()
        self.__status = SessionStatus.ACTIVE

    def invalidate(self):
        if self.isInvalidated():
            raise InvalidSessionStatusException('already invalidated')

        self.__attributes.clear()
        self.__attributes = None
        self.__status = SessionStatus.INVALIDATED

    def isInvalidated(self) -> bool:
        return self.__status == SessionStatus.INVALIDATED

    def isExpired(self) -> bool:
        return datetime.now(Session.TIMEZONE) >= self.__expired_at

    def setAttribute(self, name: str, value: typing.Any):
        self.__raiseIfInvalidatedOrExpired()
        self.__attributes[name] = value

    def getAttribute(self, name: str) -> typing.Any | None:
        self.__raiseIfInvalidatedOrExpired()
        return self.__attributes.get(name)

    def removeAttribute(self, name: str):
        self.__raiseIfInvalidatedOrExpired()
        if name in self.__attributes:
            del self.__attributes[name]

    def __raiseIfInvalidated(self):
        if self.isInvalidated():
            raise InvalidSessionStatusException(
                f'status: SessionStatus.{self.__status.name}'
            )

    def __raiseIfExpired(self):
        if self.isExpired():
            raise ExpiredSessionException(f'expires at {self.__expired_at}')

    def __raiseIfInvalidatedOrExpired(self):
        self.__raiseIfInvalidated()
        self.__raiseIfExpired()

    @property
    def id(self) -> str:
        return self.__id

    @property
    def status(self) -> SessionStatus:
        return self.__status


class SessionConfigException(SessionException):
    def __init__(self, detail: str, note: str | None):
        super().__init__(detail, note)


class SessionConfigValidationException(SessionException):
    def __init__(self, field: str, failure: str):
        super().__init__(f'validation failed. {field=} {failure=}')


class SessionConfig:
    def __init__(
        self,
        priority: int,
        sess_id_bytes: int,
        sess_timeout_sec: int,
        *,
        cookie_name: str,
        cookie_attr_path: str,
        cookie_attr_domain: str,
        cookie_attr_max_age: str,
        cookie_attr_samesite: SameSite,
        cookie_attr_secure: bool = True,
        cookie_attr_httponly: bool = True,
    ):
        self.__priority = priority
        self.__sess_id_bytes = sess_id_bytes
        self.__sess_timeout_sec = sess_timeout_sec
        self.__cookie_name = cookie_name
        self.__cookie_attr_path = cookie_attr_path
        self.__cookie_attr_domain = cookie_attr_domain
        self.__cookie_attr_max_age = cookie_attr_max_age
        self.__cookie_attr_secure = cookie_attr_secure
        self.__cookie_attr_httponly = cookie_attr_httponly
        self.__cookie_attr_samesite = cookie_attr_samesite

        self.__validate()

    def __validate(self):
        if self.__cookie_name == '':
            raise SessionConfigValidationException(
                'cookie_name', 'cookie_name is empty string'
            )

        if self.__cookie_attr_path == '':
            raise SessionConfigValidationException(
                'cookie_attr_path', 'cookie_attr_path is emyty string'
            )

    @property
    def priority(self) -> int:
        return self.__priority

    @property
    def sess_id_bytes(self) -> int:
        return self.__sess_id_bytes

    @property
    def sess_timeout_sec(self) -> int:
        return self.__sess_timeout_sec

    @property
    def cookie_name(self) -> str:
        return self.__cookie_name

    @property
    def cookie_attr_path(self) -> str:
        return self.__cookie_attr_path

    @property
    def cookie_attr_domain(self) -> str:
        return self.__cookie_attr_domain

    @property
    def cookie_attr_max_age(self) -> str:
        return self.__cookie_attr_max_age

    @property
    def cookie_attr_secure(self) -> bool:
        return self.__cookie_attr_secure

    @property
    def cookie_attr_httponly(self) -> bool:
        return self.__cookie_attr_httponly

    @property
    def cookie_attr_samesite(self) -> SameSite:
        return self.__cookie_attr_samesite


class SessionCookie(Cookie):
    def __init__(
        self,
        name: str,
        sess_id: str,
        path: str,
        domain: str,
        max_age: str,
        samesite: SameSite,
        secure: bool = True,
        httponly: bool = True,
    ):
        super().__init__(
            name,
            value=sess_id,
            path=path,
            domain=domain,
            max_age=max_age,
            samesite=samesite,
            secure=secure,
            httponly=httponly,
        )


class SessionDriverException(Exception):
    def __init__(self, detail: str, note: str | None):
        super().__init__(detail)
        if note is not None:
            self.add_note(note)


class DuplicateSessionException(SessionDriverException):
    def __init__(self, sess_id: str, note: str | None = None):
        super().__init__(
            f'duplicate session has detected. session_id={sess_id}', note
        )


class SessionNotExistException(SessionDriverException):
    def __init__(self, sess_id: str, note: str | None = None):
        super().__init__(f'session does not exist. session_id={sess_id}', note)


class SessionDriver(ABC):
    @abstractmethod
    def store(self, session: Session):
        pass

    @abstractmethod
    def find(self, sess_id: str) -> Session | None:
        pass

    @abstractmethod
    def update(self, session: Session):
        pass

    @abstractmethod
    def remove(self, sess_id: str):
        pass


class MemorySessionDriver(SessionDriver):
    def __init__(self):
        self.__storage: dict[str, Session] = {}

    def store(self, session: Session):
        if self.find(session.id) is not None:
            raise DuplicateSessionException(session.id)

        self.__storage[session.id] = session

    def find(self, sess_id: str) -> Session | None:
        return self.__storage.get(sess_id)

    def update(self, session: Session):
        old_session = self.find(session.id)
        if old_session is None:
            raise SessionNotExistException(session.id)

        if old_session is not session and not old_session.isInvalidated():
            old_session.invalidate()

        self.__storage[session.id] = session

    def remove(self, sess_id: str):
        try:
            self.__storage.pop(sess_id)
        except KeyError:
            raise SessionNotExistException(sess_id)


class SessionManager(ABC):
    """
    Sessionを管理します。
    SessionConfigごとにインスタンスが生成されるようにします。
    SessionConfigごとに管理を分けることで、Cookieのpath属性が書き換えられて不整合なパスに送信された場合でもセッションの取得不可となります。
    """

    def __init__(self, config: SessionConfig, driver: SessionDriver):
        self.__config = config
        self.__driver = driver

    @property
    def driver(self) -> SessionDriver:
        return self.__driver

    def generateNewSession(self) -> Session:
        return Session(
            self.__generate_session_id(), self.__config.sess_timeout_sec
        )

    def __generate_session_id(self) -> str:
        return generate_random_hex_str(self.__config.sess_id_bytes)

    @abstractmethod
    def addSession(self, session: Session):
        pass

    @abstractmethod
    def getSession(self, sess_id: str) -> Session | None:
        pass

    @abstractmethod
    def updateSession(self, session: Session):
        pass

    @abstractmethod
    def removeSession(self, sess_id: str):
        pass

    def issueSessionCookie(self, session: Session) -> SessionCookie:
        return SessionCookie(
            name=self.__config.cookie_name,
            sess_id=session.id,
            path=self.__config.cookie_attr_path,
            domain=self.__config.cookie_attr_domain,
            max_age=self.__config.cookie_attr_max_age,
            samesite=self.__config.cookie_attr_samesite,
            secure=self.__config.cookie_attr_secure,
            httponly=self.__config.cookie_attr_httponly,
        )


class SingleProcessSessionManager(SessionManager):
    def __init__(self, config: SessionConfig, driver: SessionDriver):
        super().__init__(config, driver)

    def addSession(self, session: Session):
        self.driver.store(session)

    def getSession(self, sess_id: str) -> Session | None:
        return self.driver.find(sess_id)

    def updateSession(self, session: Session):
        self.driver.update(session)

    def removeSession(self, sess_id: str):
        self.driver.remove(sess_id)


class MultiProcessSessionManager(SessionManager):
    pass


class SessionManagerConfig:
    def __init__(
        self, session_manager_class: type, session_driver: SessionDriver
    ):
        self.__sess_manager_cls = session_manager_class
        self.__sess_driver = session_driver

    @property
    def sessionManagerClass(self) -> type:
        return self.__sess_manager_cls

    @property
    def sessionDriver(self) -> SessionDriver:
        return self.__sess_driver


class SessionContextException(Exception):
    def __init__(self, detail: str):
        super().__init__(detail)


class SessionContextBase(ABC):
    @abstractmethod
    def __init__(
        self, session_manager: SessionManager | None, start_sess_id: str | None
    ):
        pass

    @abstractmethod
    def getSession(self, regenerate: bool = False) -> Session:
        pass

    @abstractmethod
    def invalidateSession(self):
        pass

    @abstractmethod
    def __enter__(self):
        pass

    @abstractmethod
    def __exit__(self, exc_type, exc_value, exc_traceback):
        pass

    @abstractmethod
    def issueSessionCookie(self) -> Cookie | None:
        pass


class UnhandledSessionException(SessionException):
    def __init__(self, detail: str, note: str | None = None):
        super().__init__(detail, note)


class UnhandledSessionContext(SessionContextBase):
    def __init__(self, session_manager: None, start_sess_id: None):
        pass

    def getSession(self, regenerate: bool = False) -> Session:
        raise UnhandledSessionException('session operation is not permitted')

    def invalidateSession(self):
        raise UnhandledSessionException('session operation is not permitted')

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, exc_traceback):
        if exc_type is not None:
            raise traceback.TracebackException(
                exc_type, exc_value, exc_traceback
            )

    def issueSessionCookie(self) -> Cookie | None:
        return None


class SessionContext(SessionContextBase):
    def __init__(
        self, session_manager: SessionManager, start_sess_id: str | None
    ):
        self.__session_manager: SessionManager = session_manager
        self.__handled_sessions: list[Session] = []

        self.__current_session: Session | None = None
        if start_sess_id is not None:
            start_session = self.__session_manager.getSession(start_sess_id)
            if start_session is not None:
                self.__registerHandledSession(start_session)
                self.__current_session = start_session

    def getSession(self, regenerate: bool = False) -> Session:
        if self.__current_session is None:
            regenerate = False
            self.__replaceCurrentSession()

        if (
            self.__current_session.status == SessionStatus.INVALIDATED
            or self.__current_session.isExpired()
        ):
            regenerate = True

        if regenerate:
            if not self.__current_session.isInvalidated():
                self.invalidateSession()
            self.__replaceCurrentSession()

        return self.__current_session

    def __replaceCurrentSession(self):
        new_session = self.__generateNewSession()
        self.__registerHandledSession(new_session)
        self.__current_session = new_session

    def invalidateSession(self):
        if self.__current_session is None:
            return

        self.__current_session.invalidate()

    def __registerHandledSession(self, session: Session):
        self.__handled_sessions.append(session)

    def __generateNewSession(self) -> Session:
        return self.__session_manager.generateNewSession()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, exc_traceback):

        excs: list[Exception] = []
        if exc_value is not None and isinstance(exc_value, Exception):
            excs.append(exc_value)

        try:
            self.__flushHandledSessions()
        except Exception as e:
            if len(excs) == 0:
                raise
            else:
                excs.append(e)
                raise ExceptionGroup(
                    (
                        'exception 1 was caught within the session context, '
                        'and another exception 2 occurred afterward'
                    ),
                    excs,
                ) from e

    def __flushHandledSessions(self):
        for session in self.__handled_sessions:
            match session.status:
                case SessionStatus.NEW:
                    self.__flushNewSession(session)
                case SessionStatus.ACTIVE:
                    self.__flushActiveSession(session)
                case SessionStatus.INVALIDATED:
                    self.__flushInvalidatedSession(session)
                case _:
                    raise SessionContextException(
                        'unexpected SessionStatus value. '
                        f'status={session.status}'
                    )

    def __flushNewSession(self, session: Session):
        if session.status != SessionStatus.NEW:
            raise InvalidSessionStatusException(
                f'expected=SessionStatus.NEW, but got={session.status.name}'
            )

        session.activate()
        self.__session_manager.addSession(session)

    def __flushActiveSession(self, session: Session):
        if session.status != SessionStatus.ACTIVE:
            raise InvalidSessionStatusException(
                f'expected=SessionStatus.ACTIVE, but got={session.status.name}'
            )

        self.__session_manager.updateSession(session)

    def __flushInvalidatedSession(self, session: Session):
        if session.status != SessionStatus.INVALIDATED:
            raise InvalidSessionStatusException(
                'expected=SessionStatus.INVALIDATED, '
                f'but got={session.status.name}'
            )

        self.__session_manager.removeSession(session.id)

    def issueSessionCookie(self) -> Cookie | None:
        if self.__current_session is None:
            return None

        return self.__session_manager.issueSessionCookie(self.__current_session)


class SessionRule:
    def __init__(self, session_cfg: SessionConfig):
        self.__cfg = session_cfg

    def match(self, target_session_name: str, request_path: str) -> bool:
        if not self.__match_session_name(target_session_name):
            return False

        return self.__match_session_path(request_path)

    def validateSessionID(self, target_session_id: str) -> bool:
        return len(target_session_id) == (
            self.__cfg.sess_id_bytes * 2
        ) and validate_session_id_pattern(target_session_id)

    def __match_session_name(self, target_session_name: str) -> bool:
        return target_session_name == self.__cfg.cookie_name

    def __match_session_path(self, request_path: str) -> bool:
        if request_path == self.__cfg.cookie_attr_path:
            return True

        def normalized_path(path: str) -> str:
            return path + '/' if not path.endswith('/') else path

        normalized_sess_path = normalized_path(self.__cfg.cookie_attr_path)
        normalized_request_path = normalized_path(request_path)

        return normalized_request_path.startswith(normalized_sess_path)

    @property
    def sessionName(self) -> str:
        return self.__cfg.cookie_name

    @property
    def sessionPath(self) -> str:
        return self.__cfg.cookie_attr_path

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, SessionRule):
            return False

        if other is self:
            return True

        return (
            other.sessionName == self.sessionName
            and other.sessionPath == self.sessionPath
        )

    def __hash__(self) -> int:
        return hash(self.__cfg.cookie_name) + hash(self.__cfg.cookie_attr_path)


class SessionRulePriorities:
    def __init__(self):
        self.__prioriteis: dict[int, SessionRule] = {}

    def setRule(self, priority: int, rule: SessionRule):
        self.__prioriteis[priority] = rule

    def matchAnyFirst(
        self, target_session_name: str, request_path: str
    ) -> SessionRule | None:
        sorted_keys = sorted(self.__prioriteis.keys())

        for key in sorted_keys:
            rule = self.__prioriteis[key]
            if rule.match(target_session_name, request_path):
                return rule

        return None

    def rules(self) -> list[SessionRule]:
        return self.__prioriteis.values()


class SessionManagerDivider:
    def __init__(self):
        self.__managers: dict[SessionRule, SessionManager] = {}

    def addSessionRuleAndManager(
        self, rule: SessionRule, manager: SessionManager
    ):
        self.__managers[rule] = manager

    def getSessionManagerByRule(
        self, rule: SessionRule
    ) -> SessionManager | None:
        return self.__managers.get(rule)


class SessionFacade:
    def __init__(
        self, priorities: SessionRulePriorities, divider: SessionManagerDivider
    ):
        self.__prioriteis = priorities
        self.__divider = divider

    def resolveSessionManagerAndID(
        self,
        target_session_name: str,
        target_session_id: str,
        request_path: str,
    ) -> tuple[SessionManager, str | None] | None:
        """
        SessionManagerを解決します。
        セッション名とパスにマッチするSessionManagerがなければNoneを返します。
        セッション名とパスにマッチするSessionManagerがあったが、セッションIDの形式が不正な場合、SessionManagerとNoneのタプルを返します。
        それ以外の場合、つまり、セッション名とパスにマッチするSessionManagerがあり、セッションIDの形式が適正な場合、SessionManagerとセッションIDのタプルを返します。
        """
        rule = self.__prioriteis.matchAnyFirst(
            target_session_name, request_path
        )

        if rule is None:
            return None

        valid_session_id = target_session_id
        if not rule.validateSessionID(target_session_id):
            valid_session_id = None

        manager = self.__divider.getSessionManagerByRule(rule)
        if manager is None:
            return None

        return (manager, valid_session_id)

    def getSessionManagerByPath(
        self, request_path: str
    ) -> SessionManager | None:
        for cookie_name in self.sessionCookieNames():
            manager_and_id = self.resolveSessionManagerAndID(
                cookie_name, '', request_path
            )
            if manager_and_id is not None:
                return manager_and_id[0]

        return None

    def sessionCookieNames(self) -> list[str]:
        return [rule.sessionName for rule in self.__prioriteis.rules()]
