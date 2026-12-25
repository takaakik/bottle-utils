import functools

from bottle import request, response

from .lazy import lazy


MESSAGE_KEY = str('_flash')
ROOT = '/'

# This is not to keep cookie content secret, it's to allow UTF8 cookies
SECRET = 'flash'


@lazy
def get_message():
    """
    Return currently set message and delete the cookie. This function is lazily
    evaluated so it's side effect of removing the cookie will only become
    effective when you actually use the message it returns.
    """
    response.delete_cookie(MESSAGE_KEY, path=ROOT, secret=SECRET)
    return request._message


def set_message(msg):
    """
    Sets a message and makes it available via ``request`` object. This function
    sets the message cookie and assigns the message to the
    ``bottle.request._message`` attribute.
    """
    response.set_cookie(MESSAGE_KEY, msg, path=ROOT, secret=SECRET)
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

        bottle.install(message_plugin)

    """
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        cookie = request.get_cookie(MESSAGE_KEY, str(), secret=SECRET)
        request._message = cookie
        request.message = get_message()
        response.flash = set_message
        return func(*args, **kwargs)
    return wrapper

