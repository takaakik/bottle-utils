import functools
import hmac as _hmac
import secrets as _secrets

from bottle import request, response, abort
from bottle import HTTPError as _HTTPError

from .html import HIDDEN
from .common import to_unicode

ROOT = '/'
CSRF_TOKEN = '_csrf_token'
EXPIRES = 600  # seconds
ENCODING = 'latin1'
_BOOLEAN_VALUES = {
    'true': True, 'yes': True, 'on': True, '1': True,
    'false': False, 'no': False, 'off': False, '0': False,
}


def get_conf():
    """
    Read CSRF settings from ``bottle.request.app.config``.

    Raise ``KeyError`` for a missing secret or ``ValueError`` for an invalid one.
    """
    conf = request.app.config
    csrf_secret = conf['csrf.secret']
    if not isinstance(csrf_secret, (str, bytes)) or not csrf_secret.strip():
        raise ValueError('csrf.secret must be a non-blank str or bytes')
    if isinstance(csrf_secret, str):
        try:
            csrf_secret.encode('utf-8')
        except UnicodeEncodeError:
            raise ValueError('csrf.secret must be UTF-8 encodable') from None
    csrf_token_name = str(conf.get('csrf.token_name', CSRF_TOKEN))
    csrf_path = to_unicode(conf.get('csrf.path', ROOT), ENCODING)
    try:
        cookie_expires = int(conf.get('csrf.expires', EXPIRES))
    except ValueError:
        cookie_expires = EXPIRES
    return csrf_secret, csrf_token_name, csrf_path, cookie_expires


def _cookie_bool(value, key):
    if isinstance(value, str):
        value = _BOOLEAN_VALUES.get(value.strip().lower())
    if not isinstance(value, bool):
        raise ValueError('{} must be a boolean'.format(key))
    return value


def _cookie_options(path):
    """Validate cookie attributes when setting or deleting a CSRF cookie."""
    conf = request.app.config
    options = {'path': path}
    for name in ('secure', 'httponly'):
        key = 'csrf.' + name
        if key in conf and _cookie_bool(conf[key], key):
            options[name] = True

    # Passing None to Bottle would explicitly set SameSite=None.
    if 'csrf.samesite' in conf and conf['csrf.samesite'] is not None:
        value = conf['csrf.samesite']
        if not isinstance(value, str):
            raise ValueError('csrf.samesite must be a string or None')
        value = value.strip().lower()
        if value not in ('lax', 'strict', 'none'):
            raise ValueError('csrf.samesite must be Lax, Strict or None')
        if value == 'none' and not options.get('secure'):
            raise ValueError('csrf.samesite=None requires csrf.secure=True')
        options['samesite'] = value
    return options


def _set_token_cookie(token, secret, token_name, path, expires):
    response.set_cookie(token_name, token, secret=secret, max_age=expires,
                        **_cookie_options(path))
    request.csrf_token = token


def generate_csrf_token():
    """
    Generate and set new CSRF token in cookie. The generated token is set to
    ``request.csrf_token`` attribute for easier access by other functions.

    It is generally not necessary to use this function directly.

    ``secrets.token_hex(32)`` encodes 32 random bytes from the operating
    system as a string of 64 lowercase hexadecimal characters.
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
    """
    Prepare a form for a POST handler decorated with :py:func:`~csrf_protect`.

    Reuse a valid token and refresh the cookie's maximum age, or generate
    a new token. The decorator sets the cookie and a ``Cache-Control`` header
    on the current response. Returning a separate ``bottle.HTTPResponse``
    can discard both.

    Pass ``request.csrf_token`` to the template::

        @app.get('/')
        @bottle.view('myform')
        @csrf_token
        def put_token_in_form():
            return dict(token=request.csrf_token)

    Use :py:func:`~csrf_tag` or name the hidden field according to
    ``csrf.token_name``. The default field name is ``_csrf_token``::

        <form method="POST">
            <input type="hidden" name="_csrf_token" value="{{ token }}">
            ....
        </form>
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
    """
    Check the submitted form token against the signed cookie issued by
    :py:func:`~csrf_token`. Failed checks raise HTTP 403 before the handler runs.

    After validation succeeds, the decorator generates a new token and
    sets its cookie on the current response **before calling the handler**.
    A normal return or ``bottle.redirect()`` preserves the updated cookie.
    Calling ``bottle.abort()`` or returning a separate ``bottle.HTTPResponse``
    can discard it.

    For example, redirect after a successful submission::

        @app.post('/')
        @bottle.view('myform')
        @csrf_protect
        def protected_post_handler():
            if successful:
                redirect('/someplace')
            return dict(errors="There were some errors")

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
