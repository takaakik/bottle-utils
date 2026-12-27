import base64 as _base64
import functools
import hmac as _hmac

from bottle import request, response

from ._cookies import _cookie_flags, _secret_bytes
from .lazy import lazy


MESSAGE_KEY = '_flash'
ROOT = '/'

# Bottle limits the combined name and value to 3800 characters.
_COOKIE_LIMIT = 3800
# Each unpadded Base64 character carries six bits of the SHA-256 digest.
_SIGNATURE_LENGTH = (256 + 5) // 6
_SIZE_ERROR = 'Flash message does not fit into a cookie'


def _cookie_options():
    """Validate settings whenever a Flash cookie is written or deleted."""
    conf = request.app.config
    path = conf.get('flash.path', ROOT)
    if (not isinstance(path, str) or not path.startswith('/') or
            any(not '!' <= c <= '~' or c in ';?#\\' for c in path)):
        raise ValueError('flash.path must be an absolute ASCII cookie path')
    flags = _cookie_flags(conf, 'flash', httponly=True, samesite='Lax')
    return {'path': path, **flags}


def _get_secret():
    return _secret_bytes(request.app.config['flash.secret'], 'flash.secret')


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
    Return a lazy message. Evaluating it schedules cookie deletion on the
    current response. Replacing that response can discard the deletion.
    Looking up ``request.message`` can already trigger this evaluation.
    """
    response.delete_cookie(MESSAGE_KEY, **_cookie_options())
    return request._message


def set_message(msg):
    """Sign and store a text message using the application's ``flash.secret``.
    Raise ``KeyError`` for a missing secret and ``TypeError`` for non-string
    messages. Invalid settings, oversized messages and UTF-8 encoding
    failures raise ``ValueError``. Encoding failures use the fixed message
    ``Flash message must be UTF-8 encodable``.

    Return ``None``. The default name allows 2,810 UTF-8 bytes. The last
    successful save or deletion on the current response takes effect.
    """
    secret = _get_secret()
    if not isinstance(msg, str):
        raise TypeError('Flash messages must be strings')
    # Exclude both separators. Four Base64 characters hold three bytes.
    available = _COOKIE_LIMIT - len(MESSAGE_KEY) - len('v1..') - _SIGNATURE_LENGTH
    max_bytes = available * 3 // 4
    if len(msg) > max_bytes:
        raise ValueError(_SIZE_ERROR)
    try:
        data = msg.encode('utf-8')
    except UnicodeEncodeError:
        data = None
    if data is None:
        raise ValueError('Flash message must be UTF-8 encodable')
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
    """Wrap a Bottle handler with ``request.message`` and ``response.flash()``.

    Install with ``app.install(message_plugin)`` after configuring
    ``flash.secret``. Verify the v1 HMAC-SHA256 signature before decoding
    the message. Invalid and legacy cookies yield empty text and schedule
    deletion. The signature protects integrity, not confidentiality.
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

