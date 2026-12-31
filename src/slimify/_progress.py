"""Tells how far slimify is, for whoever wants to show that."""

from collections.abc import Callable, Collection, Generator, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import TypeVar

Item = TypeVar("Item")
# Gets what happens now, how much of it is done, and how much there is. Only the
# proportion of the numbers means something, and both are 0 if nobody knows.
Listener = Callable[[str, int, int], None]


def _ignore(label: str, done: int, total: int) -> None:
    """Do nothing, because code that uses slimify didn't ask for progress."""


_listener: ContextVar[Listener] = ContextVar("listener", default=_ignore)


@contextmanager
def listen(listener: Listener) -> Generator[None]:
    """Call this function with every step that is made in the meantime."""
    token = _listener.set(listener)
    try:
        yield
    finally:
        _listener.reset(token)


def step(label: str) -> None:
    """Say what happens now, if it can't be counted."""
    _listener.get()(label, 0, 0)


def track(
    items: Collection[Item], label: str, size: Callable[[Item], int] = lambda _: 1
) -> Iterator[Item]:
    """Yield the items, and say each time how much is done.

    Pass `size` if some take much longer than others. One library can be most of a
    wheel, so a count of files would seem to get stuck there.
    """
    done, total = 0, sum(map(size, items))
    for item in items:
        _listener.get()(label, done, total)
        yield item
        done += size(item)
