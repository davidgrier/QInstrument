import importlib
import pkgutil

_subpackages: list[str] | None = None


def _get_subpackages() -> list[str]:
    global _subpackages
    if _subpackages is None:
        _subpackages = [
            name for _, name, ispkg
            in pkgutil.walk_packages(__path__, prefix=__name__ + '.')
            if ispkg
        ]
    return _subpackages


def _exported() -> list[str]:
    '''Return the names that the instrument packages export.'''
    names: list[str] = []
    for subpkg in _get_subpackages():
        try:
            mod = importlib.import_module(subpkg)
        except ImportError:
            continue
        names.extend(getattr(mod, '__all__', []))
    return names


def __getattr__(name: str):
    if name == '__all__':       # for ``import *``
        return _exported()
    for subpkg in _get_subpackages():
        try:
            mod = importlib.import_module(subpkg)
            if name in getattr(mod, '__all__', []):
                return getattr(mod, name)
        except ImportError:
            continue
    raise AttributeError(f'module {__name__!r} has no attribute {name!r}')
