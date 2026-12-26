Common utilities (``bottle_utils.common``)
==========================================

Use ``to_unicode()`` to decode byte strings and ``to_bytes()`` to encode
text. Both default to UTF-8. For example, ``to_unicode(b'hello')``
returns ``'hello'``, whereas ``str(b'hello')`` includes the bytes prefix.

Compatibility names
-------------------

Existing applications can still import these names from ``bottle_utils.common``.
They have fixed values on every supported Python version.

* ``PY2`` is ``False``.
* ``PY3`` is ``True``.
* ``unicode`` is an alias for ``str``.
* ``basestring`` is also an alias for ``str``. It does not include ``bytes``.

Use ``str`` directly in new code. For example, use ``isinstance(value, str)``
to check for text.

Module contents
---------------

.. automodule:: bottle_utils.common
   :members:
   :exclude-members: PY2, PY3, unicode, basestring
