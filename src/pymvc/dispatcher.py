from collections.abc import Callable
from typing import Any, get_type_hints


class DispatcherException(Exception):
    def _init__(self, detail: str):
        super().__init__(detail)


class MethodNotExistException(DispatcherException):
    def __init__(self, class_name: str, method_name: str):
        super().__init__(
            f'method is not exist. class={class_name}, method={method_name}'
        )


class NothingReturnTypeHintException(DispatcherException):
    def __init__(self, class_name: str, method_name: str):
        super().__init__(
            f'method does not have return type annotation. '
            f'class={class_name}, method={method_name}'
        )


class InvalidReturnTypeException(DispatcherException):
    def __init__(self, class_name: str, method_name: str):
        super().__init__(
            f'invalid method return type. '
            f'class={class_name}, method={method_name}'
        )


class MethodInvokeException(DispatcherException):
    def __init__(self, class_name: str, method_name: str, cause: Exception):
        super().__init__(
            f'failed to invoke method. '
            f'class={class_name}, method={method_name}. cause={cause}'
        )


class Dispatcher:
    def __init__(
        self, clazz: type, *args: tuple[any], **kwargs: dict[str, any]
    ):
        self.__clazz = clazz
        self.__instance = None
        self.__constract_class(*args, **kwargs)

    def __constract_class(self, *args: tuple[any], **kwargs: dict[str, any]):
        self.__instance = self.__clazz(*args, **kwargs)

    def invokeMethod(
        self, method_name: str, return_type: type, *args: Any, **kwargs: Any
    ) -> Any:
        method = self.__get_method(method_name)

        if method is None:
            raise MethodNotExistException(self.__clazz.__name__, method_name)

        if not self.__is_method_return_type(method, return_type):
            raise InvalidReturnTypeException(self.__clazz.__name__, method_name)

        try:
            return method(*args, **kwargs)
        except Exception as e:
            raise MethodInvokeException(
                self.__clazz.__name__, method_name, e
            ) from e

    def __get_method(self, method_name: str) -> Callable | None:
        if not hasattr(self.__instance, method_name):
            return None

        return getattr(self.__instance, method_name)

    def __is_method_return_type(
        self, method: Callable, expected_type: type
    ) -> bool:
        method_return_type = get_type_hints(method).get('return')

        if method_return_type is None:
            raise NothingReturnTypeHintException(
                self.__clazz.__name__, method.__name__
            )

        return (
            isinstance(expected_type, type)
            and isinstance(method_return_type, type)
            and issubclass(method_return_type, expected_type)
        )


class DispatcherNotRegisteredException(DispatcherException):
    def __init__(self, clazz: type):
        super().__init__(f'no dispatcher is registered for {clazz.__name__}')


class DispatcherHolder:
    def __init__(self):
        self.__mapping: dict[type, Dispatcher] = {}

    def addDispatcher(self, clazz: type, dispatcher: Dispatcher):
        self.__mapping[clazz] = dispatcher

    def hasRegistered(self, clazz: type) -> bool:
        return clazz in self.__mapping

    def getDispatcher(self, clazz: type) -> Dispatcher:
        try:
            return self.__mapping[clazz]
        except KeyError:
            raise DispatcherNotRegisteredException(clazz)
