"""``@read_only`` marker (LLD 1.8.1, 1.11).

Service methods that change nothing are marked ``@read_only``. Only marked methods may back an
AI tool (LLD 1.11); the tool registry checks the marker with ``is_read_only``. The marker does
not wrap or change the function: signature, coroutine status and identity are unchanged.
"""

from collections.abc import Callable
from typing import Final

_READ_ONLY_ATTRIBUTE: Final = "__g1crm_read_only__"


def read_only[F: Callable[..., object]](function: F) -> F:
    """Mark a service method as changing nothing. Returns the same function object."""
    if not callable(function):
        raise TypeError("@read_only applies to functions and methods only.")
    setattr(function, _READ_ONLY_ATTRIBUTE, True)
    return function


def is_read_only(function: object) -> bool:
    """True only for a function or (bound) method marked with ``@read_only``."""
    target = getattr(function, "__func__", function)  # bound methods
    return getattr(target, _READ_ONLY_ATTRIBUTE, False) is True
