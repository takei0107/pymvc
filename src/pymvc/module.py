import typing
from collections import deque


class ModuleException(Exception):
    def __init__(self, detail: str):
        super().__init__(detail)


class Module:
    class InvalidControllerStatusException(ModuleException):
        def __init__(self, detail: str):
            super().__init__(detail)

    def imports(self) -> list['Module']:
        """return list of Module instance"""
        return []

    def controllers(self) -> list[type]:
        """return list of Controller class (not instance)"""
        return []


class ModuleTree:
    class DetectCirculationModuleImportException(ModuleException):
        def __init__(self, from_module: Module, to_module: Module):
            from_module_name = from_module.__class__.__name__
            to_module_name = to_module.__class__.__name__
            super().__init__(
                f'circular module import detected. '
                f'from={from_module_name} to={to_module_name}'
            )

    class Node:
        def __init__(self, module: Module):
            self.__module: Module = module
            self.__children: list[ModuleTree.Node] = []

        def build(self, memo: set[type], import_stack: deque):
            for module in self.__module.imports():
                if self.__detect_circulation_import(module, import_stack):
                    raise ModuleTree.DetectCirculationModuleImportException(
                        self.__module, module
                    )

                if self.__detect_duplication_import(module, memo):
                    continue

                memo.add(type(module))
                import_stack.append(type(module))

                child_node = ModuleTree.Node(module)
                child_node.build(memo, import_stack)
                self.__children.append(child_node)

                import_stack.pop()

        def __detect_circulation_import(
            self, to: Module, import_stack: deque
        ) -> bool:
            return type(to) in import_stack

        def __detect_duplication_import(
            self, module: Module, memo: set[type]
        ) -> bool:
            return type(module) in memo

        def consumeChildren(self, consumer: typing.Callable[[Module], None]):
            for child_node in self.__children:
                child_node.consumeChildren(consumer)
            consumer(self.__module)

    def __init__(self, top_module: Module):
        self.__top_module = top_module
        self.__root: ModuleTree.Node = ModuleTree.Node(top_module)

    def build(self):
        top_module_type = type(self.__top_module)
        self.__root.build({top_module_type}, deque([top_module_type]))

    def consumeNodes(self, consumer: typing.Callable[[Module], None]):
        self.__root.consumeChildren(consumer)
