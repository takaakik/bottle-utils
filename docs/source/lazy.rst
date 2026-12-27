Lazy evaluation (``bottle_utils.lazy``)
=======================================

Use :class:`~bottle_utils.lazy.Lazy` to postpone work until you need a
result. For instance, :mod:`bottle_utils.i18n` can defer translation until
a request supplies the language. Evaluate the proxy in the intended context.

Creating and evaluating a proxy
-------------------------------

Calling a decorated function creates a proxy. Python evaluates the argument
expressions immediately, but the function body runs later. Changes to mutable
arguments can therefore affect the result.

.. code-block:: python

    from bottle_utils.lazy import lazy

    calls = []

    @lazy
    def greet(name, *, greeting):
        calls.append(name)
        return f'{greeting}, {name}!'

    message = greet('Ada', greeting='Hello')
    assert len(calls) == 0
    assert str(message) == 'Hello, Ada!'
    assert len(calls) == 1
    assert message == 'Hello, Ada!'
    assert len(calls) == 2
    assert str(message) == 'Hello, Ada!'
    assert len(calls) == 3

Handle failures where the value is used. This conversion fails during
stringification, after the proxy has been created.

.. code-block:: python

    from bottle_utils.lazy import Lazy

    number = Lazy(int, 'invalid')
    try:
        str(number)
    except ValueError:
        print('Invalid number')
    else:
        raise AssertionError('Expected a conversion error')

Deferring a call does not memoize it. Logging a proxy and then rendering
it can repeat side effects. Use :func:`~bottle_utils.lazy.caching_lazy`
to reuse a successful result within one proxy. Avoid sharing cached
request-specific values between requests.

Which operations evaluate the proxy?
------------------------------------

* Looking up a missing attribute or method evaluates the result and looks
  up the attribute there. Indexing delegates to the result as well.
  Assigning an attribute does not forward the assignment.
* ``str()`` and ``bytes()`` use the conversion helpers in
  :mod:`bottle_utils.common`. Representation, formatting, truth testing
  and hashing also evaluate the proxy. Avoid dictionary keys whose
  evaluated hash can change.
* All six comparisons and addition in either direction can evaluate both
  operands. The proxy also delegates left-hand ``%``, including string
  interpolation. It does not implement subtraction, multiplication,
  division or ``len()``. The result must support the requested operation.
* ``proxy()`` calls the evaluated result with no arguments. A non-callable
  result raises ``TypeError``.

Limits of the proxy
-------------------

``type(proxy)`` reports the proxy type. Reading ``proxy.__class__``
evaluates the result and returns its class. Consequently, even
``isinstance(proxy, str)`` can run the function and return true for a
proxy holding text. This does not make the proxy a native string.

Avoid wrapping a lazy result in another lazy call. In particular,
:func:`~bottle_utils.i18n.i18n_url` currently wraps the lazy result of
``i18n_path()``. Calling ``str()`` on the outer proxy can raise
``TypeError`` because its string conversion can return the inner proxy.

Bottle checks request extension attributes for descriptor support.
Looking up ``request.message`` can therefore trigger a missing attribute
lookup on the :doc:`Flash <flash>` proxy and schedule cookie deletion
before explicit string conversion.

Module contents
---------------

.. automodule:: bottle_utils.lazy
   :members:
