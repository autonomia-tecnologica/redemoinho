"""Keeps an old module name working after the module was split: every attribute lives in one owner.

Reading, assigning and deleting an attribute of the facade reaches the owner module, so
`patch.object(facade, ...)` also reaches the calls inside the owners.
"""
import sys
import types


def install(module_name, owners):
    """Turn the loaded module `module_name` into a facade over `owners`; its own globals stay its own."""
    facade = sys.modules[module_name]
    # Fixed at load: `patch.object` deletes before it restores, and the name must still find its module.
    names = {name: module for module in owners for name, value in vars(module).items()
             if not name.startswith("__") and not isinstance(value, types.ModuleType) and name not in vars(facade)}

    class Facade(types.ModuleType):
        def __getattr__(self, name):
            module = names.get(name)
            if module is None:
                raise AttributeError(f"module {module_name!r} has no attribute {name!r}")
            return getattr(module, name)

        def __setattr__(self, name, value):
            module = names.get(name)
            if module is None:
                super().__setattr__(name, value)
            else:
                setattr(module, name, value)

        def __delattr__(self, name):
            module = names.get(name)
            if module is None:
                super().__delattr__(name)
            else:
                delattr(module, name)

    facade.__class__ = Facade
