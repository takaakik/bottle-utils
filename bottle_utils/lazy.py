"""Deferred calls with optional per-proxy caching.

.. moduleauthor:: Outernet Inc <hello@outernet.is>
"""

from functools import wraps

from .common import to_unicode, to_bytes

__all__ = ('Lazy', 'CachingLazy', 'lazy', 'caching_lazy')


class Lazy(object):
    """Defer a call to ``_func(*args, **kwargs)`` without caching its result.

    The proxy holds references to the callable and its arguments. Each
    evaluation calls the function again. Reserve ``_func`` for the callable
    itself. Exceptions from the call can surface when using the proxy.

    Only selected operations delegate to the result. For example, ``str``,
    ``bool`` and missing attribute lookups evaluate the proxy. Calling the
    proxy evaluates it and then calls the result without arguments.
    """

    def __init__(self, _func, *args, **kwargs):
        self._func = _func
        self._args = args
        self._kwargs = kwargs

    def _eval(self):
        return self._func(*self._args, **self._kwargs)

    @staticmethod
    def _eval_other(other):
        try:
            return other._eval()
        except AttributeError:
            return other

    def __getattr__(self, attr):
        obj = self._eval()
        return getattr(obj, attr)

    # We don't need __setattr__ and __delattr__ because the proxy object is not
    # really an object.

    def __getitem__(self, key):
        obj = self._eval()
        return obj.__getitem__(key)

    @property
    def __class__(self):
        return self._eval().__class__

    def __repr__(self):
        return repr(self._eval())

    def __str__(self):
        return to_unicode(self._eval())

    def __bytes__(self):
        return to_bytes(self._eval())

    def __call__(self):
        return self._eval()()

    def __format__(self, format_spec):
        return self._eval().__format__(format_spec)

    def __mod__(self, other):
        return self._eval().__mod__(other)

    # Being explicit about all comparison methods to avoid double-calls

    def __lt__(self, other):
        other = self._eval_other(other)
        return self._eval() < other

    def __le__(self, other):
        other = self._eval_other(other)
        return self._eval() <= other

    def __gt__(self, other):
        other = self._eval_other(other)
        return self._eval() > other

    def __ge__(self, other):
        other = self._eval_other(other)
        return self._eval() >= other

    def __eq__(self, other):
        other = self._eval_other(other)
        return self._eval() == other

    def __ne__(self, other):
        other = self._eval_other(other)
        return self._eval() != other

    # We mostly use this for strings, so having just __add__ is fine

    def __add__(self, other):
        other = self._eval_other(other)
        return self._eval() + other

    def __radd__(self, other):
        return self._eval_other(other) + self._eval()

    def __bool__(self):
        return bool(self._eval())

    def __hash__(self):
        return hash(self._eval())


class CachingLazy(Lazy):
    """Defer a call like :class:`Lazy` and keep the first result per proxy.

    Later evaluations reuse the same object. If the first call raises,
    the exception propagates but the proxy currently retains ``None``.
    Discard the proxy after a failure.
    """

    def __init__(self, _func, *args, **kwargs):
        self._called = False
        self._cached = None
        super(CachingLazy, self).__init__(_func, *args, **kwargs)

    def _eval(self):
        if self._called:
            return self._cached
        self._called = True
        self._cached = self._func(*self._args, **self._kwargs)
        return self._cached


def lazy(fn):
    """Decorate ``fn`` so each call creates a fresh :class:`Lazy` proxy.

    The wrapper records positional and keyword arguments immediately.
    Evaluating the proxy calls ``fn`` with those arguments each time.
    """
    @wraps(fn)
    def wrapper(*args, **kwargs):
        return Lazy(fn, *args, **kwargs)
    return wrapper


def caching_lazy(fn):
    """Decorate ``fn`` so each call creates a fresh :class:`CachingLazy` proxy.

    Only evaluations of the same proxy share a result. Separate calls
    with identical arguments create independent proxies.
    """
    @wraps(fn)
    def wrapper(*args, **kwargs):
        return CachingLazy(fn, *args, **kwargs)
    return wrapper
