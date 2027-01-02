import enum
import sys
from collections.abc import Iterator
from http import cookies


class CookieException(Exception):
    def __init__(self, detail: str):
        super().__init__(detail)


class SameSite(enum.StrEnum):
    STRICT = 'Strict'
    LAX = 'Lax'
    NONE = 'None'
    _EMPTY = ''


class Cookie(cookies.SimpleCookie):
    def __init__(
        self,
        name: str,
        value: str,
        *,
        expires: str = '',
        path: str = '',
        comment: str = '',
        domain: str = '',
        max_age: str = '',
        secure: bool = True,
        httponly: bool = True,
        version: str = '',
        samesite: SameSite = SameSite._EMPTY,
        partitioned: bool = False,
    ):
        self.__name = name
        self.__value = value

        try:
            super().__setitem__(name, value)
            morsel = super().__getitem__(name)

            morsel['expires'] = expires
            morsel['path'] = path
            morsel['comment'] = comment
            morsel['domain'] = domain
            morsel['max-age'] = max_age
            morsel['secure'] = secure
            morsel['version'] = version
            morsel['httponly'] = httponly

            if sys.version_info >= (3, 8):  # noqa: UP036
                morsel['samesite'] = samesite.value

            if sys.version_info >= (3, 14):
                morsel['partitioned'] = partitioned
        except Exception as e:
            raise CookieException('failed to initialize Cookie class') from e

    def getAttrs(self) -> dict[str, str | None]:
        try:
            morsel = super().__getitem__(self.__name)
            attrs = {
                key: None if type(value) is bool else value
                for key, value in morsel.items()
                if (key != 'samesite' and key != 'partitioned')
                and (
                    (type(value) is str and value != '')
                    or (type(value) is bool and value)
                )
            }

            if sys.version_info >= (3, 8):  # noqa: UP036
                if morsel['samesite']:
                    attrs['samesite'] = None

            if sys.version_info >= (3, 14):
                if morsel['partitioned']:
                    attrs['partitioned'] = None

            return attrs

        except Exception as e:
            raise CookieException('error occured while processing Cookie') from e

    def toSetCookieHeader(self) -> tuple[str, str, dict[str, str | None]]:
        return ('Set-Cookie', f'{self.__name}={self.__value}', self.getAttrs())

    @property
    def name(self) -> str:
        return self.__name

    @property
    def value(self) -> str:
        return self.__value


class CookieBuilder:
    def __init__(self, name: str, value: str):
        self.__name = name
        self.__value = value
        self.__expires = ''
        self.__path = ''
        self.__comment = ''
        self.__domain = ''
        self.__max_age = ''
        self.__secure = True
        self.__version = ''
        self.__httponly = True
        self.__samesite = SameSite._EMPTY
        self.__partitioned = False

    def expires(self, value: str) -> 'CookieBuilder':
        self.__expires = value
        return self

    def path(self, value: str) -> 'CookieBuilder':
        self.__path = value
        return self

    def comment(self, value: str) -> 'CookieBuilder':
        self.__comment = value
        return self

    def domain(self, value: str) -> 'CookieBuilder':
        self.__domain = value
        return self

    def max_age(self, value: str) -> 'CookieBuilder':
        self.__max_age = value
        return self

    def secure(self, flag: bool) -> 'CookieBuilder':
        self.__secure = flag
        return self

    def version(self, value: str) -> 'CookieBuilder':
        self.__version = value
        return self

    def httponly(self, flag: bool) -> 'CookieBuilder':
        self.__httponly = flag
        return self

    def samesite(self, flag: bool) -> 'CookieBuilder':
        self.__samesite = flag
        return self

    def partitioned(self, flag: bool) -> 'CookieBuilder':
        self.__partitioned = flag
        return self

    def build(self) -> Cookie:
        return Cookie(
            self.__name,
            self.__value,
            expires=self.__expires,
            path=self.__path,
            comment=self.__comment,
            domain=self.__domain,
            max_age=self.__max_age,
            secure=self.__secure,
            httponly=self.__httponly,
            version=self.__version,
            samesite=self.__samesite,
            partitioned=self.__partitioned,
        )


class CookieHolder:
    def __init__(self):
        self.__holder: list[Cookie] = []

    def append(self, cookie: Cookie):
        self.__holder.append(cookie)

    def __iter__(self) -> Iterator[Cookie]:
        return iter(self.__holder)
