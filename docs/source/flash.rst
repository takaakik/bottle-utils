Flash messages (``bottle_utils.flash``)
=======================================

Flash messages are messages that are generated in one handler and displayed to
the user in another. Commonly, this is done when you want to redirect to
another path and still show the results of an operation performed in another.
One example would be "You have logged out" message after logging the user out.

There are several ways to do this, but storing the message in a cookie is the
most straightforward. This module provides methods for doing just that.

Messages must be UTF-8 encodable Unicode strings.

Basic usage
-----------

Before upgrading, generate a separate secret for your application once,
for example with ``secrets.token_hex(32)``. Keep it out of source control
and use a different key for CSRF and other purposes. Supply the same Flash
key to all workers and keep it across restarts. Generating a new key at
startup invalidates pending messages. Set ``FLASH_SECRET`` in the environment
before running this local example. This JSON endpoint demonstrates Flash only.
Protect state-changing routes separately. The decorators in :doc:`csrf`
read form fields and do not extract tokens from JSON bodies.

.. code-block:: python

    import os
    from bottle import Bottle, abort, request, response, redirect, template
    from bottle_utils.flash import message_plugin

    app = Bottle()
    app.config['flash.secret'] = os.environ['FLASH_SECRET']
    app.install(message_plugin)

    @app.post('/save')
    def save():
        data = request.json
        if not isinstance(data, dict) or not isinstance(data.get('message'), str):
            abort(400)
        message = data['message']
        try:
            if len(message) > 2810 or len(message.encode('utf-8')) > 2810:
                abort(413)
        except UnicodeEncodeError:
            abort(400)
        response.flash(message)
        redirect('/result')

    @app.get('/result')
    def result():
        return template('<p>{{ message }}</p>', message=request.message)

The plugin checks the key before handling each request. A missing key raises
``KeyError``. A blank key or a value other than bytes or UTF-8 encodable text
raises ``ValueError``. The old ``flash.SECRET`` constant has been removed.
Upgrade all workers together. Pending messages in old cookies are discarded
without deserialization.

POST a JSON object such as ``{"message": "Saved"}`` to ``/save`` and
follow the redirect. The example checks the default cookie's 2,810-byte
limit before saving.
The result page uses SimpleTemplate's escaped output for HTML text.

Flash treats messages as plain text. A valid signature does not make text
safe to render as HTML. Avoid raw output (``{{!message}}``) and escape the
message for the context in which you display it.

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
Base64 without padding. The cookie contains ``v1.<payload>.<signature>``.
HMAC-SHA256 covers the purpose, version, cookie name and encoded payload.
Flash checks the signature with ``hmac.compare_digest()`` before decoding
canonical URL-safe Base64 and strict UTF-8. Signing protects integrity.
Users can read the message, so keep sensitive information out of cookies.

With the default cookie name (``_flash``), a message can contain up to
2,810 UTF-8 bytes. Multibyte characters reduce the number of characters
that fit. The limit accounts for the cookie name, format and signature
within Bottle's 3,800-character allowance for the name and value. Oversized
messages raise ``ValueError`` without replacing the current message.

Bottle's limit excludes attributes such as ``Path`` and ``SameSite``.
A long path can push the complete ``Set-Cookie`` header beyond 4 KiB.
Browsers vary in their size limits and how they count attributes.
Keep messages and paths short and test the browsers you support.
Acceptance by Bottle or WebTest does not guarantee browser storage.

Saving messages and handling errors
-----------------------------------

``response.flash()`` checks the secret first, then raises ``TypeError`` for
a message that is not a ``str``. If the character count alone exceeds the
byte limit, the size error takes precedence even for invalid Unicode.
Otherwise Flash encodes the text before checking the byte count. Encoding
failures raise ``ValueError`` with the fixed message
``Flash message must be UTF-8 encodable``. Update code that catches only
``UnicodeEncodeError`` to catch ``ValueError``, which also covers size and
configuration errors. These validation failures leave the current message
and pending cookie operations unchanged.

For UTF-8 conversion failures, Flash omits the input from the exception
message and arguments and leaves the original encoding error out of the
exception chain. This also applies to Flash and CSRF secret validation.
Disable debug mode in production. Traceback tools and application
performance monitoring (APM) services may still capture local variables.

Consumption and response handling
---------------------------------

The plugin verifies the cookie before the handler runs. Invalid cookies
produce an empty message and are scheduled for deletion. For valid cookies,
evaluating the :py:class:`~bottle_utils.lazy.Lazy` object schedules deletion.
Even looking up ``request.message`` can trigger evaluation in Bottle.
Do not rely on deletion being deferred until string conversion.
The timing of lazy evaluation is under review for Phase 4G.

Within one response, the last successful Flash cookie operation takes
effect. Read the current message before calling ``response.flash()`` to
save a new one for the next request. Evaluating the new message in the
same request schedules its deletion again.

Normal handler returns and Bottle's ``redirect()`` preserve pending cookie
changes. Returning a separate ``HTTPResponse`` or calling ``abort()`` can
discard a save or deletion. Scheduling deletion only affects the current
response. The browser must receive and apply the final cookie header.

Flash keeps no server-side record of consumption and does not bind messages
to an authentication session. A valid signed cookie can be replayed.
Multiple tabs or concurrent requests can display the same message or
overwrite each other's changes. Exactly-once display is not guaranteed.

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
