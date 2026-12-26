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
    secret = SomeSecretValue
    token_name = _csrf_token
    path = /
    expires = 600

``secret`` setting is the only setting you really must override. Not having
this setting set will result in ``KeyError`` exception.

When using dict-based configuration, prefix each key with ``csrf.``.

The keys have following meaning:

- ``csrf.secret`` setting is a secret key used for setting cookies; it should
  be fairly random and difficult to guess
- ``csrf.token_name`` setting is the name of the cookie and form field that
  contain the token
- ``csrf.path`` setting is the path of the cookie
- ``csrf.expires`` setting is in seconds and sets the cookie's max-age


Token format
------------

New tokens use 32 random bytes from Python's ``secrets`` module. Each
token is a string of 64 lowercase hexadecimal characters. Existing signed
cookies containing text or legacy ASCII byte tokens remain valid under
the same signing key. Reused byte tokens are saved as text on GET.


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


