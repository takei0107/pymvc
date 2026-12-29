import pytest

from pymvc import Module, ModuleTree


class ConfiguredModule(Module):
    def __init__(self, children=(), controllers=()):
        self.children = list(children)
        self.controller_classes = list(controllers)

    def imports(self) -> list[Module]:
        return self.children

    def controllers(self) -> list[type]:
        return self.controller_classes


class RootModule(ConfiguredModule):
    pass


class LeftModule(ConfiguredModule):
    pass


class RightModule(ConfiguredModule):
    pass


class SharedModule(ConfiguredModule):
    pass


class ControllerA:
    pass


class ControllerB:
    pass


def test_module_defaults_to_no_imports_or_controllers():
    module = Module()

    assert module.imports() == []
    assert module.controllers() == []


def test_module_exposes_imports_and_controllers():
    child = SharedModule()
    module = RootModule([child], [ControllerA, ControllerB])

    assert module.imports() == [child]
    assert module.controllers() == [ControllerA, ControllerB]


def test_module_tree_consumes_children_before_parents_and_deduplicates_types():
    root = RootModule(
        [
            LeftModule([SharedModule()]),
            RightModule([SharedModule()]),
        ]
    )
    tree = ModuleTree(root)
    tree.build()
    visited: list[str] = []

    tree.consumeNodes(lambda module: visited.append(type(module).__name__))

    assert visited == [
        'SharedModule',
        'LeftModule',
        'RightModule',
        'RootModule',
    ]


def test_module_tree_detects_self_import_cycle():
    root = RootModule()
    root.children.append(root)
    tree = ModuleTree(root)

    with pytest.raises(
        ModuleTree.DetectCirculationModuleImportException,
        match='from=RootModule to=RootModule',
    ):
        tree.build()


def test_module_tree_detects_cycle_back_to_root_module():
    root = RootModule()
    child = LeftModule([root])
    root.children.append(child)
    tree = ModuleTree(root)

    with pytest.raises(
        ModuleTree.DetectCirculationModuleImportException,
        match='from=LeftModule to=RootModule',
    ):
        tree.build()


def test_module_tree_detects_cycle_between_nested_imports():
    root = RootModule()
    first = LeftModule()
    second = RightModule([first])
    first.children.append(second)
    root.children.append(first)
    tree = ModuleTree(root)

    with pytest.raises(
        ModuleTree.DetectCirculationModuleImportException,
        match='from=RightModule to=LeftModule',
    ):
        tree.build()
