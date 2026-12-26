import base64 as _base64
import functools
import hmac as _hmac

from bottle import request, response

from .lazy import lazy


MESSAGE_KEY = '_flash'
ROOT = '/'

# Bottle limits the combined name and value to 3800 characters.
_COOKIE_LIMIT = 3800
# Each unpadded Base64 character carries six bits of the SHA-256 digest.
_SIGNATURE_LENGTH = (256 + 5) // 6
_SIZE_ERROR = 'Flash message does not fit into a cookie'
_BOOLEAN_VALUES = {
    'true': True, 'yes': True, 'on': True, '1': True,
    'false': False, 'no': False, 'off': False, '0': False,
}


def _cookie_bool(value, key):
    if isinstance(value, str):
        value = _BOOLEAN_VALUES.get(value.strip().lower())
    if not isinstance(value, bool):
        raise ValueError('{} must be a boolean'.format(key))
    return value


def _cookie_options():
    """Validate settings whenever a Flash cookie is written or deleted."""
    conf = request.app.config
    path = conf.get('flash.path', ROOT)
    if (not isinstance(path, str) or not path.startswith('/') or
            any(not '!' <= c <= '~' or c in ';?#\\' for c in path)):
        raise ValueError('flash.path must be an absolute ASCII cookie path')
    options = {'path': path}
    for name, default in (('secure', False), ('httponly', True)):
        key = 'flash.' + name
        if _cookie_bool(conf.get(key, default), key):
            options[name] = True

    # Passing None to Bottle would explicitly set SameSite=None.
    value = conf.get('flash.samesite', 'Lax')
    if value is not None:
        if not isinstance(value, str):
            raise ValueError('flash.samesite must be a string or None')
        value = value.strip().lower()
        if value not in ('lax', 'strict', 'none'):
            raise ValueError('flash.samesite must be Lax, Strict or None')
        if value == 'none' and not options.get('secure'):
            raise ValueError('flash.samesite=None requires flash.secure=True')
        options['samesite'] = value
    return options


def _get_secret():
    secret = request.app.config['flash.secret']
    if not isinstance(secret, (str, bytes)) or not secret.strip():
        raise ValueError('flash.secret must be a non-blank str or bytes')
    if isinstance(secret, bytes):
        return secret
    try:
        return secret.encode('utf-8')
    except UnicodeEncodeError:
        raise ValueError('flash.secret must be UTF-8 encodable') from None


def _encode(data):
    return _base64.urlsafe_b64encode(data).rstrip(b'=').decode('ascii')


def _signature(payload, secret):
    # NUL separates the purpose, version, cookie name and Base64 payload.
    data = f'bottle_utils.flash\0v1\0{MESSAGE_KEY}\0{payload}'.encode('ascii')
    return _encode(_hmac.digest(secret, data, 'sha256'))


def _decode_message(value, secret):
    """Return None for invalid cookies, preserving valid empty messages."""
    if len(MESSAGE_KEY) + len(value) > _COOKIE_LIMIT or not value.isascii():
        return None
    parts = value.split('.')
    if len(parts) != 3 or parts[0] != 'v1':
        return None
    _, payload, signature = parts
    if not _hmac.compare_digest(_signature(payload, secret), signature):
        return None
    # Reject the standard alphabet before b64decode warns on Python 3.15.
    if '+' in payload or '/' in payload:
        return None
    try:
        padded = payload + '=' * (-len(payload) % 4)
        data = _base64.b64decode(padded, altchars=b'-_', validate=True)
        # Reject padding and non-canonical trailing bits.
        if _encode(data) != payload:
            return None
        return data.decode('utf-8')
    except ValueError:
        return None


@lazy
def get_message():
    """
    Return a lazy message. Evaluating it schedules cookie deletion.
    Looking up ``request.message`` can already trigger this evaluation.
    """
    response.delete_cookie(MESSAGE_KEY, **_cookie_options())
    return request._message


def set_message(msg):
    """
    Sign and store a text message using the application's ``flash.secret``.
    Raise TypeError for non-string messages and ValueError if the encoded
    message cannot fit in the cookie.
    """
    secret = _get_secret()
    if not isinstance(msg, str):
        raise TypeError('Flash messages must be strings')
    # Exclude both separators. Four Base64 characters hold three bytes.
    available = _COOKIE_LIMIT - len(MESSAGE_KEY) - len('v1..') - _SIGNATURE_LENGTH
    max_bytes = available * 3 // 4
    if len(msg) > max_bytes:
        raise ValueError(_SIZE_ERROR)
    data = msg.encode('utf-8')
    if len(data) > max_bytes:
        raise ValueError(_SIZE_ERROR)
    payload = _encode(data)
    value = f'v1.{payload}.{_signature(payload, secret)}'
    if len(MESSAGE_KEY) + len(value) > _COOKIE_LIMIT:
        raise ValueError(_SIZE_ERROR)
    # Clear expiry attributes left by an earlier deletion on this response.
    response.set_cookie(MESSAGE_KEY, value, max_age='', expires='',
                        **_cookie_options())
    if hasattr(request, '_message'):
        del request._message
    request._message = msg


def message_plugin(func):
    """
    Manages flash messages. This is a Bottle plugin that adds attributes to
    ``bottle.request`` and ``bottle.response`` objects for setting and
    consuming the flash messages.

    See `Basic usage`_.

    Example::

        app.config['flash.secret'] = os.environ['FLASH_SECRET']
        app.install(message_plugin)

    """
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        secret = _get_secret()
        cookie = request.cookies.get(MESSAGE_KEY)
        message = '' if cookie is None else _decode_message(cookie, secret)
        if message is None:
            response.delete_cookie(MESSAGE_KEY, **_cookie_options())
            message = ''
        request._message = message
        request.message = get_message()
        response.flash = set_message
        return func(*args, **kwargs)
    return wrapper

