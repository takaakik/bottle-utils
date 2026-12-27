from bottle import request

from ..common import to_unicode
from ..lazy import lazy


@lazy
def _message(message):
    """Translate a form message when the current request has a translator."""
    try:
        translator = request.gettext
    except AttributeError:
        return message
    return to_unicode(translator.gettext(message))
