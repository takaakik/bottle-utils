import base64 as _base64
import functools
import hmac as _hmac

from bottle import request, response

from .lazy import lazy


MESSAGE_KEY = '_flash'
ROOT = '/'

# Bottle limits the combined name and value to 3800 characters.
_COOKIE_LIMIT = 3800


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
    response.delete_cookie(MESSAGE_KEY, path=ROOT)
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
    payload = _encode(msg.encode('utf-8'))
    value = f'v1.{payload}.{_signature(payload, secret)}'
    if len(MESSAGE_KEY) + len(value) > _COOKIE_LIMIT:
        raise ValueError('Flash message does not fit into a cookie')
    response.set_cookie(MESSAGE_KEY, value, path=ROOT)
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
            response.delete_cookie(MESSAGE_KEY, path=ROOT)
            message = ''
        request._message = message
        request.message = get_message()
        response.flash = set_message
        return func(*args, **kwargs)
    return wrapper

