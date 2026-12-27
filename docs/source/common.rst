Common utilities (``bottle_utils.common``)
==========================================

Use ``to_unicode()`` to decode byte strings and ``to_bytes()`` to encode
text. Both default to UTF-8. For example, ``to_unicode(b'hello')``
returns ``'hello'``, whereas ``str(b'hello')`` includes the bytes prefix.

Text and bytes
--------------

Choose the encoding at the boundary where data enters or leaves the
application. These helpers convert other objects through their string
representation. They do not treat ``None`` as missing or empty.

.. code-block:: python

    from bottle_utils.common import to_bytes, to_unicode

    text = '日本語 한국어 🙂'
    assert to_unicode(to_bytes(text)) == text
    assert to_unicode(None) == 'None'
    assert to_bytes(0) == b'0'
    assert to_bytes('café', 'ascii') == b'caf'

Decoding invalid UTF-8 bytes can raise ``UnicodeDecodeError``. Encoding
text with ``to_bytes()`` can silently discard characters. For strict
conversion use ``text.encode('utf-8')`` directly. Use the escaping
helpers only in their intended HTML contexts (see :doc:`html`).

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

For mapping checks, import ``MutableMapping`` from ``collections.abc``.
AJAX and i18n use the local alias ``DictMixin`` for that class.
It is not exported by ``bottle_utils.common``.

Module contents
---------------

.. automodule:: bottle_utils.common
   :members:
   :exclude-members: PY2, PY3, unicode, basestring
