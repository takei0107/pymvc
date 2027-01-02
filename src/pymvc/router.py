import builtins
import http
import re
from typing import Optional

PATH_CAPTURE_PATTERN = r'\{(\w+)(?::(\w+))?\}'
INF = 2**62


def URL_PARAM_CAPTURE_PATTERN_SUPPLIER(name: str) -> str:
    return f'(?P<{name}>[^/]+)'


def is_valid_url_param_type(type_name: str) -> bool:
    return (
        type_name == 'str'
        or type_name == 'int'
        or type_name == 'float'
        or type_name == 'bool'
    )


class RouterException(Exception):
    def __init__(self, detail: str):
        super().__init__(detail)


class DuplicatedRouteException(RouterException):
    def __init__(
        self,
        http_method: http.HTTPMethod,
        path: str,
        prev_class_name: str,
        prev_method_name: str,
        current_class_name: str,
        current_method_name: str,
    ):
        super().__init__(
            'duplicate route detected. '
            f'{http_method=} '
            f'prev_class={prev_class_name} '
            f'prev_method={prev_method_name} '
            f'current_class={current_class_name} '
            f'current_method={current_method_name}'
        )


class InvalidURLParamTypeException(RouterException):
    def __init__(self, type_name: str):
        super().__init__(f'invalid URL param type. {type_name=}')


class UnsupportedHTTPMethodException(RouterException):
    def __init__(self, http_method: http.HTTPMethod):
        super().__init__(f'unsupported HTTP-Method. {http_method=}')


class RouteNotExistException(RouterException):
    def __init__(self, http_method: http.HTTPMethod, path: str):
        super().__init__(f'route is not exist. {http_method=} {path=}')


class Router:
    class CompiledRoute:
        class MatchResult:
            def __init__(
                self, group_dict: dict[str, str], param_mappings: dict[str, str]
            ):
                self.__group_dict = group_dict
                self.__param_mappings = param_mappings
                self.__nparams = len(self.__param_mappings)

            @property
            def nparams(self) -> int:
                return self.__nparams

            def getParams(self) -> dict[str, str | int | float | bool]:
                params: dict[str, str | int | float | bool] = {}

                for name, value in self.__group_dict.items():
                    type_name = self.__param_mappings[name]

                    if not is_valid_url_param_type(type_name):
                        raise InvalidURLParamTypeException(type_name)

                    if type_name != 'str':
                        cast = getattr(builtins, type_name)
                        params[name] = cast(value)
                    else:
                        params[name] = value

                return params

        def __init__(self, pattern: re.Pattern, param_mappings: dict[str, str]):
            self.__pattern = pattern
            self.__param_mappings = param_mappings

        def fullmatch(
            self, req_path: str
        ) -> Optional['Router.Route.MatchResult']:
            match = self.__pattern.fullmatch(req_path)

            if match is None:
                return None

            return Router.CompiledRoute.MatchResult(
                match.groupdict(), self.__param_mappings
            )

    class Route:
        def __init__(self, path: str, action: tuple[type, str]):
            self.__path: str = path
            self.__clazz: type = action[0]
            self.__method_name: str = action[1]
            self.__compiled_route: Router.CompiledRoute | None = None

        def compile(self):
            pattern = ''
            pos = 0
            param_mappings: dict[str, str] = {}

            for m in re.finditer(PATH_CAPTURE_PATTERN, self.__path):
                pattern += re.escape(self.__path[pos : m.start()])
                name = m.group(1)
                type_name = m.group(2) or 'str'

                if not is_valid_url_param_type(type_name):
                    raise InvalidURLParamTypeException(type_name)

                param_mappings[name] = type_name
                pattern += URL_PARAM_CAPTURE_PATTERN_SUPPLIER(name)
                pos = m.end()

            pattern += re.escape(self.__path[pos:])
            self.__compiled_route = Router.CompiledRoute(
                re.compile(pattern), param_mappings
            )

        def match(
            self, req_path: str
        ) -> Optional['Router.CompiledRoute.MatchResult']:
            if self.__compiled_route is None:
                raise RouterException(
                    f'route has not been compiled. '
                    f'class={self.__class__.__name__}'
                )
            return self.__compiled_route.fullmatch(req_path)

        @property
        def path(self) -> str:
            return self.__path

        @property
        def clazz(self) -> type:
            return self.__clazz

        @property
        def method_name(self) -> str:
            return self.__method_name

    class SelectedRoute:
        def __init__(
            self,
            route: 'Router.Route',
            match_result: 'Router.CompiledRoute.MatchResult',
        ):
            self.__route = route
            self.__match_result = match_result

        @property
        def route(self) -> 'Router.Route':
            return self.__route

        @property
        def match_result(self) -> 'Router.CompiledRoute.MatchResult':
            return self.__match_result

    class Routes:
        def __init__(self, http_method: http.HTTPMethod):
            self.__http_method: http.HTTPMethod = http_method
            self.__routes: list[Router.Route] = []

        def searchRoute(self, path: str) -> Optional['Router.Route']:
            for route in self.__routes:
                if path == route.path:
                    return route
            return None

        def add(self, path: str, action: tuple[type, str]):
            route = Router.Route(path, action)
            self.__routes.append(route)

        def compileAllRoute(self):
            for route in self.__routes:
                route.compile()

        def select(self, req_path: str) -> Optional['Router.SelectedRoute']:
            return self.__select_min_params_route(req_path)

        def __select_min_params_route(
            self, req_path: str
        ) -> Optional['Router.SelectedRoute']:
            result: Router.SelectedRoute | None = None
            min_params = INF
            for route in self.__routes:
                match_result = route.match(req_path)

                if match_result is None:
                    continue

                if match_result.nparams < min_params:
                    result = Router.SelectedRoute(route, match_result)
                    min_params = match_result.nparams

            return result

        def __iter__(self):
            return iter(self.__routes)

    def __init__(self):
        self.__GET_routes = Router.Routes(http.HTTPMethod.GET.name)
        self.__HEAD_routes = Router.Routes(http.HTTPMethod.HEAD.name)
        self.__POST_routes = Router.Routes(http.HTTPMethod.POST.name)
        self.__PUT_routes = Router.Routes(http.HTTPMethod.PUT.name)
        self.__DELETE_routes = Router.Routes(http.HTTPMethod.DELETE.name)

    def __get_routes(self, http_method: http.HTTPMethod) -> 'Router.Routes':
        match http_method:
            case http.HTTPMethod.GET:
                return self.__GET_routes
            case http.HTTPMethod.HEAD:
                return self.__HEAD_routes
            case http.HTTPMethod.POST:
                return self.__POST_routes
            case http.HTTPMethod.PUT:
                return self.__PUT_routes
            case http.HTTPMethod.DELETE:
                return self.__DELETE_routes
            case _:
                raise UnsupportedHTTPMethodException(http_method)

    def register(
        self, http_method: http.HTTPMethod, path: str, action: tuple[type, str]
    ):
        routes: Router.Routes = self.__get_routes(http_method)

        if (prev_route := routes.searchRoute(path)) is not None:
            raise DuplicatedRouteException(
                http_method,
                path,
                prev_route.clazz.__name__,
                prev_route.method_name,
                action[0].__name__,
                action[1],
            )

        routes.add(path, action)

        if http_method == http.HTTPMethod.GET:
            self.__HEAD_routes.add(path, action)

    def compileRoutes(self):
        self.__GET_routes.compileAllRoute()
        self.__HEAD_routes.compileAllRoute()
        self.__POST_routes.compileAllRoute()
        self.__PUT_routes.compileAllRoute()
        self.__DELETE_routes.compileAllRoute()

    def resolve(
        self, http_method: http.HTTPMethod, req_path: str
    ) -> 'Router.SelectedRoute':
        routes: Router.Routes = self.__get_routes(http_method)

        selected_route: Router.SelectedRoute | None = routes.select(req_path)
        if selected_route is None:
            raise RouteNotExistException(http_method, req_path)

        return selected_route

    def routes(self) -> dict[http.HTTPMethod, 'Router.Routes']:
        return {
            http.HTTPMethod.GET: self.__GET_routes,
            http.HTTPMethod.HEAD: self.__HEAD_routes,
            http.HTTPMethod.POST: self.__POST_routes,
            http.HTTPMethod.PUT: self.__PUT_routes,
            http.HTTPMethod.DELETE: self.__DELETE_routes,
        }
