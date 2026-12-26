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
    Create and set CSRF token in preparation for subsequent POST request. This
    decorator is used to set the token. It also sets the ``'Cache-Control'``
    header in order to prevent caching of the page on which the token appears.

    When an existing token cookie is found, it is reused. The existing token is
    reset so that the expiration time is extended each time it is reused.

    The POST handler must use the :py:func:`~csrf_protect` decotrator for the
    token to be used in any way.

    The token is available in the ``bottle.request`` object as ``csrf_token``
    attribute::

        @app.get('/')
        @bottle.view('myform')
        @csrf_token
        def put_token_in_form():
            return dict(token=request.csrf_token)

    In a view, you can render this token as a hidden field inside the form. The
    hidden field must have a name ``_csrf_token``::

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
    Perform CSRF protection checks. Performs checks to determine if submitted
    form data matches the token in the cookie. It is assumed that the GET
    request handler successfully set the token for the request and that the
    form was instrumented with a CSRF token field. Use the
    :py:func:`~csrf_token` decorator to do this.

    If the handler function returns (i.e., it is not interrupted with
    ``bottle.abort()``, ``bottle.redirect()``, and similar functions that throw
    an exception, a new token is set and response is returned to the requester.
    It is therefore recommended to perform a reidrect on successful POST.

    Generally, the handler does not need to do anything
    CSRF-protection-specific. All it needs is the decorator::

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
    Generte HTML for hidden form field. This is a convenience function to
    generate a simple hidden input field. It does not accept any arguments
    since it uses the ``bottle.request`` object to obtain the token.

    If the handler in which this function is invoked is not decorated with
    :py:func:`~csrf_token`, an ``AttributeError`` will be raised.

    :returns:   HTML markup for hidden CSRF token field
    """
    _, token_name, _, _ = get_conf()
    token = request.csrf_token
    return HIDDEN(token_name, token)
