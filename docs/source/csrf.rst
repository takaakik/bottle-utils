CSRF protection (``bottle_utils.csrf``)
=======================================

This module contains decorators and functions for facilitating `CSRF 
<http://en.wikipedia.org/wiki/Cross-site_request_forgery>`_ protection.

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
token is a string of 64 lowercase hexadecimal characters. Existing signed
cookies containing text or legacy ASCII byte tokens remain valid under
the same signing key. Reused byte tokens are saved as text on GET.
Empty tokens, non-ASCII tokens and values of other types are rejected.
GET requests replace unusable tokens. POST requests compare nonempty
ASCII tokens with ``hmac.compare_digest()`` and reject invalid input with
HTTP 403.


Caveat
------

As with most common CSRF protection schemes, decorators in this module will
prevent the user from opening two forms and submitting them one after the
other. This also applies to cases where forms are fetched from server side
using XHR.

Every form must have a token, and a token must match the one in the cookie.
However, there is only one cookie for the whole site. When you submit a form,
the token in the cookie is replaced with a new one, making tokens in any of the
previously opened forms invalid. The result is that form submission results in
an HTTP 403 response (Forbidden).

If the signed cookie is valid but the form token is missing or does not
match, the 403 response deletes the cookie. For example, submitting a
stale form in a second tab deletes the new cookie issued to the first
tab. Reload any open forms that share this cookie before submitting them
again. A missing cookie or an invalid signature still results in a 403
response without a deletion header.

You need to decide whether you can live with this behavior before using this
module. In case of XHR, consolidating different forms into a single form or
fetching tokens separately may be viable solutions.


.. note::
    A possible workaround for applications loading forms (and tokens) using XHR
    would be to reload all tokens on the page whenever one of the forms is
    submitted.

Functions and decorators
------------------------

.. automodule:: bottle_utils.csrf
   :members:
   :exclude-members: get_conf


