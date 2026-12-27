import functools
import hmac as _hmac
import secrets as _secrets

from bottle import request, response, abort
from bottle import HTTPError as _HTTPError

from ._cookies import _cookie_flags, _secret_bytes
from .html import HIDDEN
from .common import to_unicode

ROOT = '/'
CSRF_TOKEN = '_csrf_token'
EXPIRES = 600  # seconds
ENCODING = 'latin1'


def get_conf():
    """Return ``(secret, token_name, path, expires)`` from the current app.

    Keep the original ``csrf.secret`` object. Convert ``csrf.token_name``
    to text (default ``_csrf_token``) and decode byte paths in ``csrf.path``
    as Latin-1 (default ``/``). Convert ``csrf.expires`` to integer seconds,
    using 600 if omitted or if conversion raises ``ValueError``. Other
    conversion errors such as ``TypeError`` for ``None`` propagate.

    A missing secret raises ``KeyError`` and an invalid one raises
    ``ValueError``. Cookie flags are checked separately on write or deletion.
    """
    conf = request.app.config
    csrf_secret = conf['csrf.secret']
    # Validate only: get_conf() returns the original secret object.
    _secret_bytes(csrf_secret, 'csrf.secret')
    csrf_token_name = str(conf.get('csrf.token_name', CSRF_TOKEN))
    csrf_path = to_unicode(conf.get('csrf.path', ROOT), ENCODING)
    try:
        cookie_expires = int(conf.get('csrf.expires', EXPIRES))
    except ValueError:
        cookie_expires = EXPIRES
    return csrf_secret, csrf_token_name, csrf_path, cookie_expires


def _cookie_options(path):
    """Validate cookie attributes when setting or deleting a CSRF cookie."""
    conf = request.app.config
    flags = _cookie_flags(conf, 'csrf', httponly=False, samesite=None)
    return {'path': path, **flags}


def _set_token_cookie(token, secret, token_name, path, expires):
    response.set_cookie(token_name, token, secret=secret, max_age=expires,
                        **_cookie_options(path))
    request.csrf_token = token


def generate_csrf_token():
    """Set a new signed cookie and ``request.csrf_token``. Return ``None``.

    ``secrets.token_hex(32)`` produces 64 lowercase hexadecimal characters
    from 32 random bytes. This function does not validate a submission.
    """
    secret, token_name, path, expires = get_conf()
    token = _secrets.token_hex(32)
    _set_token_cookie(token, secret, token_name, path, expires)


def _ascii_token(value):
    """Return ASCII text for current and legacy tokens, or None if invalid."""
    if not isinstance(value, (str, bytes)) or not value.isascii():
        return None
    return value.decode('ascii') if isinstance(value, bytes) else value


def csrf_token(func):
    """Prepare a form for a POST handler decorated with :py:func:`~csrf_protect`.

    Reuse a valid token and refresh the cookie's maximum age, or generate
    a new token. The decorator sets the cookie and a ``Cache-Control`` header
    on the current response. Returning a separate ``bottle.HTTPResponse``
    can discard both.

    Use :func:`csrf_tag` or pass ``request.csrf_token`` to a hidden field
    named by ``csrf.token_name`` (default ``_csrf_token``). Protect the
    submission separately with :func:`csrf_protect`.
    """
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        secret, token_name, path, expires = get_conf()
        token = _ascii_token(request.get_cookie(token_name, secret=secret))
        if token:
            _set_token_cookie(token, secret, token_name, path, expires)
        else:
            generate_csrf_token()
        # Pages with CSRF tokens should not be cached
        response.headers['Cache-Control'] = ('no-cache, max-age=0, '
                                             'must-revalidate, no-store')
        return func(*args, **kwargs)
    return wrapper


def csrf_protect(func):
    """Check the submitted form token against the signed cookie issued by
    :py:func:`~csrf_token`. Failed checks raise HTTP 403 before the handler runs.

    After validation succeeds, the decorator generates a new token and
    sets its cookie on the current response **before calling the handler**.
    A normal return or ``bottle.redirect()`` preserves the updated cookie.
    Calling ``bottle.abort()`` or returning a separate ``bottle.HTTPResponse``
    can discard it.

    A missing or falsy cookie value after signature verification results
    in 403 without deletion. Otherwise a missing, invalid or mismatched
    form token schedules deletion on the 403 response. Only the comparison
    of nonempty ASCII tokens uses ``hmac.compare_digest()``.
    """
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        secret, token_name, path, expires = get_conf()
        token = request.get_cookie(token_name, secret=secret)
        if not token:
            abort(403, 'The form you submitted is invalid or has expired')
        submitted = _ascii_token(request.forms.get(token_name))
        expected = _ascii_token(token)
        if (not submitted or not expected or
                not _hmac.compare_digest(submitted, expected)):
            error = _HTTPError(
                403, 'The form you submitted is invalid or has expired')
            error.delete_cookie(token_name, **_cookie_options(path))
            raise error
        generate_csrf_token()
        return func(*args, **kwargs)
    return wrapper


def csrf_tag():
    """
    Generate a hidden input using ``csrf.token_name`` and ``request.csrf_token``.

    :raises AttributeError: If ``request.csrf_token`` has not been set for
        the current request.
    :returns:   HTML markup for hidden CSRF token field
    """
    _, token_name, _, _ = get_conf()
    token = request.csrf_token
    return HIDDEN(token_name, token)
