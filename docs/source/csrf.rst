CSRF protection (``bottle_utils.csrf``)
=======================================

This module uses a signed double-submit cookie to protect forms against
cross-site request forgery (CSRF). The browser sends a signed cookie and
the form submits the token in a hidden field. Bottle verifies the cookie
signature before the decorator compares the two token values.

The module does not automatically bind tokens to an authenticated session.
If an attacker can inject a valid signed cookie into another user's browser
and supply the matching form token, the check can succeed across sessions.
Applications exposed to cookie injection should use protection that binds
tokens to the current session, as recommended in the
`OWASP CSRF Prevention Cheat Sheet
<https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html>`_.

A protected form
----------------

Set ``CSRF_SECRET`` in the environment to a persistent signing key as
described below. The GET handler prepares a token. The POST handler runs
only after the decorator verifies the submission.

.. code-block:: python

    import os
    from bottle import Bottle
    from bottle_utils.csrf import csrf_token, csrf_tag, csrf_protect

    app = Bottle()
    secret = os.environ['CSRF_SECRET']
    app.config['csrf.secret'] = secret

    @app.get('/')
    @csrf_token
    def show_form():
        return '<form method="post">' + csrf_tag() + '<button>Send</button></form>'

    @app.post('/')
    @csrf_protect
    def submit():
        return 'Accepted'

Bottle handles signed cookie serialization and verification. Bottle 0.13
uses pickle for these cookies. Keep the signing key private and separate
from other keys. A compromised key can allow unsafe deserialization.

App configuration
-----------------

Functions in this module require the Bottle application to be `configured
<https://bottlepy.org/docs/stable/configuration.html>`_ with CSRF-specific
options.

Here is an example of file-based configuration::

    [csrf]
    secret = REPLACE_WITH_YOUR_OWN_RANDOM_SECRET
    token_name = _csrf_token
    path = /
    expires = 600

When using dict-based configuration, prefix each key with ``csrf.``.

The keys have following meaning:

- ``csrf.secret`` is the required key used to sign cookies
- ``csrf.token_name`` setting is the name of the cookie and form field that
  contain the token
- ``csrf.path`` setting is the path of the cookie
- ``csrf.expires`` setting is in seconds and sets the cookie's max-age


Signing key requirements
------------------------

Replace the placeholder before use. A missing ``csrf.secret`` raises
``KeyError``. Supply a UTF-8 encodable ``str`` or a ``bytes`` value. Empty
values, whitespace-only values and other types raise ``ValueError``.
Binary keys need not be valid UTF-8. The library preserves the original
key, including any leading or trailing whitespace.

No minimum length is enforced. We recommend generating a key once from
at least 32 bytes of cryptographically secure randomness. For example,
use ``secrets.token_hex(32)`` to generate a key suitable for text settings.
Store it in a secret manager or a protected configuration file outside
version control. Keep it out of logs. Load the same key across all workers
and restarts so each worker can verify cookies issued by the others.
Changing the key invalidates existing signatures.


Cookie attributes
-----------------

For backward compatibility, ``csrf.secure`` and ``csrf.httponly`` default to
``False``, and ``csrf.samesite`` defaults to Python ``None``. All three
attributes are omitted by default. For production sites served over HTTPS,
we recommend the following settings. Here ``secret`` is the signing key
loaded from secure storage::

    app.config.update({
        'csrf.secret': secret,
        'csrf.secure': True,
        'csrf.httponly': True,
        'csrf.samesite': 'Lax',
    })

Equivalent INI configuration for ``app.config.load_config()``::

    [csrf]
    secret = REPLACE_WITH_YOUR_OWN_RANDOM_SECRET
    secure = true
    httponly = true
    samesite = Lax

- ``csrf.secure`` restricts cookie transmission to secure connections.
  The setting does not change with the request scheme. On plain HTTP,
  a missing Secure cookie can cause form submissions to fail with 403.
- ``csrf.httponly`` prevents JavaScript from reading the cookie through
  ``document.cookie``. The browser can still send it with requests.
  HttpOnly does not prevent XSS in general. Scripts on the page can
  still read the token in a hidden form field.
- ``csrf.samesite`` controls cross-site cookie delivery. ``Lax`` allows
  ordinary top-level link navigation, while ``Strict`` limits delivery
  to same-site requests. The string ``'None'`` permits cross-site use
  subject to browser policy and requires ``csrf.secure=True``. Python
  ``None`` omits the attribute and leaves the default to the browser.
  To omit it in an INI file, leave out the ``samesite`` line.

The two boolean options accept Python booleans or the strings
``true``/``false``, ``yes``/``no``, ``on``/``off`` and ``1``/``0``.
Python integers are rejected. All three options ignore case and surrounding
whitespace in strings. Invalid values raise ``ValueError`` when the cookie
is written or deleted, including on reuse and rotation. Loading the
configuration or calling ``get_conf()`` alone does not validate these options.

WebTest checks response headers, cookie paths, deletion and Secure cookie
transmission using simulated HTTP and HTTPS requests. Use a real browser
to verify acceptance of Secure cookies, JavaScript access restrictions
and cross-site behaviour, including third-party cookie policies.


Token format
------------

New tokens use 32 random bytes from Python's ``secrets`` module. Each
token is a string of 64 lowercase hexadecimal characters. The decorators
also accept existing nonempty ASCII tokens stored as text or legacy bytes
in a cookie signed with the same key. GET requests save reused byte tokens
as text and replace unusable tokens.

On POST, the decorator rejects missing, empty, non-ASCII or incorrectly
typed tokens with HTTP 403. It compares nonempty ASCII tokens using
``hmac.compare_digest()`` to avoid short-circuiting on differences in
their contents. This applies only to the comparison. Parsing, validation
and the rest of the request do not have a constant-time guarantee.


Token lifetime and multiple tabs
--------------------------------

``csrf.expires`` controls the cookie's maximum age in the browser. Reusing
a token on GET refreshes that age. The server does not track when tokens
were issued, enforce an expiration deadline or record which tokens have
been used. Rotation does not guarantee single use. A previously issued
signed cookie and its matching form token can still pass validation
together while the signing key remains valid.

Forms sharing the same cookie can affect each other, including forms
loaded by JavaScript. For example:

1. Two tabs load forms with the same token.
2. The first tab submits its form. Once the browser stores the replacement
   cookie, the second tab's form contains a stale token.
3. Submitting the stale form returns HTTP 403 and normally clears the
   replacement cookie. Reload forms that share the cookie before retrying.


Response handling
-----------------

The decorators set cookies on Bottle's current response. On GET,
``csrf_token`` also sets ``Cache-Control`` to discourage caching the form.
Returning a separate ``bottle.HTTPResponse`` can discard both headers,
leaving the browser without the cookie needed to submit the form.

On POST, ``csrf_protect`` prepares the replacement cookie after the CSRF
check succeeds and before the handler runs. A normal return or
``bottle.redirect()`` preserves the update. Calling ``bottle.abort()`` or
returning a separate response can discard it. The HTTP status alone does
not determine whether the browser receives the new cookie.

When the cookie contains a valid token but the submitted token is missing
or incorrect, the decorator sets a deletion cookie on the 403 error.
A custom 403 handler that returns a string preserves this header. Returning
a separate ``bottle.HTTPResponse`` can discard it. A missing cookie or
invalid signature results in a 403 without a deletion header.


Functions and decorators
------------------------

.. automodule:: bottle_utils.csrf
   :members:
