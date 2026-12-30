import io
import typing

from .dispatcher import DispatcherHolder
from .router import Router


def args_attributes(arg_name: str, arg_type: type):
    def decorator(func):
        if not hasattr(func, '_args_attributes'):
            func._args_attributes = {}
        attr_mapping = func._args_attributes
        attr_mapping[arg_name] = arg_type
        func._args_attributes = attr_mapping
        return func

    return decorator


class ActionException(Exception):
    def __init__(self, detail: str):
        super().__init__(detail)


class ActionParams:
    def getSupportedArgsObject(self, arg_type: type) -> typing.Any:
        raise NotImplementedError('must override in subclass')


class Action:
    class ArgsAttributesException(Exception):
        def __init__(self, arg_name: str, arg_type: type):
            self.__arg_name = arg_name
            self.__arg_type = arg_type

        @property
        def argName(self) -> str:
            return self.__arg_name

        @property
        def argType(self) -> type:
            return self.__arg_type

    class UnsupportedActionArgsTypeException(ActionException):
        def __init__(
            self,
            class_name: str,
            method_name: str,
            arg_name: str,
            arg_type: type,
        ):
            super().__init__(
                f'unsupported arg type of action method. {class_name=} {method_name=} {arg_name=} {arg_type=}'
            )

    def __init__(
        self, selected_route: Router.SelectedRoute, action_params: ActionParams
    ):
        self.__selected_route = selected_route
        self.__action_params = action_params

    def dispatch(self, dispatcher_holder: DispatcherHolder) -> 'ActionResult':
        clazz = self.__selected_route.route.clazz
        method_name = self.__selected_route.route.method_name
        try:
            kwargs = self.__resolve_method_kwargs(clazz, method_name)
            self.__merge_url_params(kwargs)

            dispatcher = dispatcher_holder.getDispatcher(clazz)
            return dispatcher.invokeMethod(method_name, ActionResult, **kwargs)
        except Action.ArgsAttributesException as e:
            raise Action.UnsupportedActionArgsTypeException(
                clazz.__name__, method_name, e.argName, e.argType
            ) from e

    def __resolve_method_kwargs(
        self, clazz: type, method_name: str
    ) -> dict[str, typing.Any]:

        if (method_def := vars(clazz).get(method_name)) is None:
            raise ActionException(
                f"{clazz.__name__} does not have method '{method_name}'"
            )

        return self.__get_args_attributes(method_def)

    def __get_args_attributes(self, method_def) -> dict[str, typing.Any]:
        args = {}

        if hasattr(method_def, '_args_attributes'):
            args_attributes = method_def._args_attributes
            for arg_name, arg_type in args_attributes.items():
                if (
                    obj := self.__action_params.getSupportedArgsObject(arg_type)
                ) is None:
                    raise Action.ArgsAttributesException(arg_name, arg_type)
                args[arg_name] = obj

        return args

    def __merge_url_params(self, to: dict[str, typing.Any]):
        url_params = self.__selected_route.match_result.getParams()
        to.update(url_params)


class ActionResult:
    def toReader(self) -> (io.RawIOBase, int):
        raise NotImplementedError('must override in subclass')

    @property
    def contentType(self) -> str:
        raise NotImplementedError('must override in subclass')


class Redirect(ActionResult):
    def __init__(self, location: str, is_permanently: bool = False):
        self.__location = location
        self.__is_permanentry = is_permanently

    def permanently(self) -> 'Redirect':
        self.__is_permanentry = True
        return self

    def toLocationHeader(self) -> tuple[str, str]:
        return ('Location', self.__location)

    @property
    def location(self) -> str:
        return self.__location

    @property
    def isPermanentry(self) -> bool:
        return self.__is_permanentry
