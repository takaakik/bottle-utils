from urllib.parse import quote

from bottle import request

__all__ = ('PY3', 'PY2', 'unicode', 'basestring', 'to_unicode', 'to_bytes',
           'attr_escape', 'html_escape', 'full_url', 'urlquote')

ESCAPE_MAPPING = (
    ('&', '&amp;'),
    ('"', '&quot;'),
    ('\n', '&#10;'),
    ('\r', '&#13;'),
    ('\t', '&#9;'),
)

HTML_ESCAPE_MAPPING = ESCAPE_MAPPING + (
    ('<', '&lt;'),
    ('>', '&gt;'),
)

PY2 = False
PY3 = True
unicode = str
basestring = str


def to_unicode(v, encoding='utf8'):
    """Return text, keeping an existing ``str`` unchanged.

    Decode bytes with ``encoding`` (UTF-8 by default). Invalid bytes can
    raise ``UnicodeDecodeError``. If decoding raises ``AttributeError`` or
    ``UnicodeEncodeError``, use ``str(v)`` instead. This also handles values
    without a decoder, including numbers and ``None``.
    """
    if isinstance(v, str):
        return v
    try:
        return v.decode(encoding)
    except (AttributeError, UnicodeEncodeError):
        return str(v)


def to_bytes(v, encoding='utf8'):
    """Return bytes, keeping an existing ``bytes`` value unchanged.

    Encode text using ``encoding`` (UTF-8 by default), silently dropping
    unencodable characters. On ``AttributeError``, including when the value
    has no encoder, encode ``str(v)`` strictly. This fallback can raise
    ``UnicodeEncodeError``. An unknown codec can raise ``LookupError``.
    """
    if isinstance(v, bytes):
        return v
    try:
        return v.encode(encoding, errors='ignore')
    except AttributeError:
        return str(v).encode(encoding)


def attr_escape(attr):
    """Escape text for a double-quoted HTML attribute value.

    Replace ampersands, double quotes, carriage returns, newlines and tabs.
    Single quotes remain literal. Supply the surrounding double quotes
    separately. This function does not validate names or URL schemes.
    """
    for s, r in ESCAPE_MAPPING:
        attr = attr.replace(s, r)
    return attr


def html_escape(html):
    """Escape plain text for insertion into HTML element content.

    Escape angle brackets as well as the characters handled by
    :func:`attr_escape`. Apply once. Already escaped entities will have
    their ampersands escaped again. See :doc:`html` for rendering examples.
    """
    for s, r in HTML_ESCAPE_MAPPING:
        html = html.replace(s, r)
    return html


def _urlparts(req):
    parts = req.urlparts
    env = req.environ
    if not env.get('HTTP_X_FORWARDED_HOST') and not env.get('HTTP_HOST'):
        # Bottle appends the port to SERVER_NAME without bracketing bare IPv6.
        name = env.get('SERVER_NAME', '')
        if name.count(':') >= 2 and not name.startswith('['):
            parts = parts._replace(netloc='[' + name + ']' + parts.netloc[len(name):])
    return parts


def full_url(path='/'):
    """Return an absolute URL built from the current Bottle request.

    Include the scheme and hostname, enclosing IPv6 addresses in brackets.
    Keep explicit nonzero ports, including 80 and 443. Append ``path``
    (default ``/``) verbatim. Include a leading slash and any desired mount
    or query yourself. The request host is not validated. Compare
    :func:`bottle_utils.html.full_url`, which omits both standard ports.
    """
    parts = _urlparts(request)
    hostname = parts.hostname
    if ':' in hostname:
        hostname = '[' + hostname + ']'
    url = parts.scheme + '://' + hostname
    if parts.port:
        url += ':' + str(parts.port)
    return url + path


def urlquote(s):
    """Return percent-encoded text using :func:`to_bytes` and UTF-8.

    Slashes remain literal. Spaces become ``%20`` and literal plus signs
    become ``%2B``. Supply unquoted input.
    """
    s = to_bytes(s)
    return quote(s)
