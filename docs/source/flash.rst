Flash messages (``bottle_utils.flash``)
=======================================

Flash messages are messages that are generated in one handler and displayed to
the user in another. Commonly, this is done when you want to redirect to
another path and still show the results of an operation performed in another.
One example would be "You have logged out" message after logging the user out.

There are several ways to do this, but storing the message in a cookie is the
most straightforward. This module provides methods for doing just that.

Unicode strings are fully supported.

Basic usage
-----------

Before upgrading, generate a separate secret for your application once,
for example with ``secrets.token_hex(32)``. Store it securely and supply the
same value to all workers. Configure ``flash.secret`` before installing
:py:func:`~bottle_utils.flash.message_plugin` on your application::

    import os
    import bottle
    from bottle_utils.flash import message_plugin

    app = bottle.default_app()
    app.config['flash.secret'] = os.environ['FLASH_SECRET']
    app.install(message_plugin)

The plugin checks the key before handling each request. A missing key raises
``KeyError``. A blank key or a value other than bytes or UTF-8 encodable text
raises ``ValueError``. The old ``flash.SECRET`` constant has been removed.
Upgrade all workers together. Pending messages in old cookies are discarded
without deserialization.

This makes ``bottle.request.message`` object and ``bottle.response.flash()``
method available to all request handlers. To set a message, use
``response.flash()``::

    response.flash('This is my message')

To show the message in the interface, make the ``request.message`` object
available to your template's context and simply output it in your template::

    <p class="flash">{{ message }}</p>

Cookie settings
---------------

Flash now sets ``HttpOnly`` and ``SameSite=Lax`` by default. This intentional
change prevents JavaScript from reading the cookie and can affect cross-site
requests. ``flash.secure`` defaults to ``False`` for HTTP development. For
production over HTTPS, use these settings on the app configured above::

    app.config.update({
        'flash.secure': True,
        'flash.httponly': True,
        'flash.samesite': 'Lax',
        'flash.path': '/',
    })

Alternatively, keep the secret in the environment and load the following
settings with ``app.config.load_config('flash.ini')`` before serving requests.

.. code-block:: ini

    [flash]
    secure = yes
    httponly = yes
    samesite = Lax
    path = /

* Boolean options accept Python booleans or the strings ``true/false``,
  ``yes/no``, ``on/off`` and ``1/0``. Integers are invalid. Boolean strings and
  SameSite names ignore case and surrounding whitespace.
* ``flash.samesite`` accepts ``Lax``, ``Strict`` or the string ``'None'``. The
  last option requires ``flash.secure=True``. Python ``None`` omits the attribute.
  In an INI file, ``samesite = None`` is a string.
* ``flash.path`` defaults to ``ROOT`` (normally ``/``). Use a path such as
  ``/sub`` covering both the sending and receiving routes. It must start with
  a slash and contain only visible ASCII characters, excluding semicolons,
  question marks, hash signs and backslashes. Percent-encode spaces and
  non-ASCII characters before configuration.

When changing paths, expire the old Flash cookie at its original path and
domain before issuing one at the new path. Otherwise a browser may send
both cookies with the same name. The request does not identify their paths,
so do not rely on their order. An old message can appear repeatedly while
consuming it deletes the cookie at the new path instead.

Flash validates these options when setting or deleting a cookie and raises
``ValueError`` for invalid settings. WebTest checks response headers and
CookieJar behavior for paths and HTTPS. Use real browsers to verify cross-site
navigation, JavaScript access restrictions and browser cookie policies.

How it works
------------

Flash accepts only ``str`` messages. It encodes the UTF-8 text with URL-safe
Base64 and signs the cookie with HMAC-SHA256. Signing does not encrypt the
message. Keep sensitive information out of Flash cookies.

With the default cookie name (``_flash``), a message can contain up to
2,810 UTF-8 bytes. Multibyte characters reduce the number of characters
that fit. The limit accounts for the cookie name, format and signature
within Bottle's 3,800-character allowance for the name and value. Oversized
messages raise ``ValueError`` without replacing the current message.

Flash checks the character count before encoding. If that count alone
exceeds the byte limit, the size error takes precedence even for text
that cannot be encoded as UTF-8. Otherwise invalid text raises
``UnicodeEncodeError`` before the encoded byte count can be checked.

Bottle's limit excludes attributes such as ``Path`` and ``SameSite``.
A long path can push the complete ``Set-Cookie`` header beyond 4 KiB.
Browsers vary in their size limits and how they count attributes.
Keep messages and paths short and test the browsers you support.
Acceptance by Bottle or WebTest does not guarantee browser storage.

The plugin verifies the cookie before the handler runs. Invalid cookies
produce an empty message and are scheduled for deletion. For valid cookies,
evaluating the :py:class:`~bottle_utils.lazy.Lazy` object schedules deletion.
Even looking up ``request.message`` can trigger evaluation in Bottle.

Within one response, the last successful Flash cookie operation takes
effect. Read the current message before calling ``response.flash()`` to
save a new one for the next request. Evaluating the new message in the
same request schedules its deletion again.

.. warning::

   There is no mechanism for automatically clearing messages if they are not
   consumed. Therefore, it is important to consume it at the very next step
   user takes in your app. Otherwise, the message may appear on an unexpected
   page at unexpected time, taken out of context, and confuse the user.

Functions and plugins
---------------------

.. automodule:: bottle_utils.flash
   :members:
   :exclude-members: get_message

   .. autofunction:: get_message()
