"""
.. module:: bottle_utils.http
   :synopsis: HTTP headers and streaming responses

.. moduleauthor:: Outernet Inc <hello@outernet.is>
"""

import os
import time
import functools
from io import BytesIO as _BytesIO, UnsupportedOperation as _UnsupportedOperation
from math import floor as _floor

from bottle import (HTTPResponse, HTTPError, parse_date, parse_range_header,
                    request, response)

MIME_TYPES = {
    # Text/Code
    'txt': 'text/plain',
    'html': 'text/html',
    'css': 'text/css',
    'js': 'text/javascript',

    # Image
    'gif': 'image/gif',
    'jpg': 'image/jpeg',
    'tiff': 'image/tiff',
    'png': 'image/png',
    'svg': 'image/svg+xml',

    # Data/Document
    'pdf': 'application/pdf',
    'xml': 'text/xml',
    'json': 'application/json',

    # Video
    'mp4': 'video/mp4',
    'm4v': 'video/mp4',
    'ogv': 'video/ogg',
    'flv': 'video/x-flv',
    'webm': 'video/webm',
    '3gp': 'video/3gpp',
    'mpeg': 'video/mpeg',
    'mpg': 'video/mpeg',

    # Audio
    'mp3': 'audio/mpeg',
    'ogg': 'audio/ogg',
    'flac': 'audio/flac',
    'm4a': 'audio/mp4',
    'mpg': 'video/mpeg',

    # Other
    'zip': 'application/zip',
    'gz': 'application/gzip',
}
EXTENSIONS = list(MIME_TYPES.keys())
DEFAULT_TYPE = MIME_TYPES['txt']
TIMESTAMP_FMT = '%a, %d %b %Y %H:%M:%S GMT'

# HTTP uses English names regardless of the process LC_TIME setting.
_WEEKDAYS = ('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday',
             'Saturday', 'Sunday')
_MONTHS = ('Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
           'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec')


def no_cache(func):
    """Set Cache-Control to ``private, no-cache`` on the handler's response,
    including a returned or raised ``HTTPResponse``. Private caches must
    revalidate before reuse. Use ``no-store`` to prohibit storage.
    A later replacement response needs its own cache policy.

    This includes ``HTTPError`` and redirects. Put ``roca_view`` outside
    this decorator to preserve its XHR-specific ``no-store`` policy.
    """
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        try:
            resp = func(*args, **kwargs)
        except HTTPResponse as exc:
            exc.headers['Cache-Control'] = 'private, no-cache'
            raise
        target = resp if isinstance(resp, HTTPResponse) else response
        target.headers['Cache-Control'] = 'private, no-cache'
        return resp
    return wrapper


def get_mimetype(filename):
    """Look up the final extension or a single dotted extension such as
    ``.pdf``. Matching is case-sensitive. Unknown types use ``DEFAULT_TYPE``.
    A bare ``.html`` selects ``text/html``, but ``dir/.html`` has no
    extension and falls back to ``text/plain``.
    """
    filename = os.fspath(filename)
    _, ext = os.path.splitext(filename)
    if not ext and isinstance(filename, str) and filename.startswith('.'):
        ext = filename
    return MIME_TYPES.get(ext[1:], DEFAULT_TYPE)


def _http_date(utc, style):
    weekday = _WEEKDAYS[utc.tm_wday]
    month = _MONTHS[utc.tm_mon - 1]
    day, year = utc.tm_mday, utc.tm_year
    clock = f'{utc.tm_hour:02}:{utc.tm_min:02}:{utc.tm_sec:02}'
    if style == 'rfc850':
        return f'{weekday}, {day:02}-{month}-{year % 100:02} {clock} GMT'
    if style == 'asctime':
        return f'{weekday[:3]} {month} {day:2} {clock} {year:04}'
    return f'{weekday[:3]}, {day:02} {month} {year:04} {clock} GMT'


def format_ts(seconds=None):
    """Format seconds since the Unix epoch as an English IMF-fixdate in GMT.
    If ``seconds`` is omitted or ``None``, use the current time.
    The result is independent of the locale and the legacy ``TIMESTAMP_FMT``.
    """
    return _http_date(time.gmtime(seconds), 'imf')


def iter_read_range(fd, offset, length, chunksize=1024*1024):
    """Return an iterator that allows reading files in chunks. The ``fd`` should
    be a file-like object that has a ``read()`` method. The ``offset`` value
    sets the start offset of the read. If the ``fd`` object does not support
    ``seek()``, skip bytes in chunks from the current position. The caller
    retains ownership of the stream, even when the iterator is closed early.

    ``length`` argument specifies the amount of data to read. The read is not
    done in one go, but in chunks. The size of a chunk is specified using
    ``chunksize``, which must be positive.
    The generator checks this on first iteration, raising ``ValueError``
    for a nonpositive chunk size. Reading stops early at EOF.
    """
    if chunksize <= 0:
        raise ValueError('chunksize must be positive')
    seek = getattr(fd, 'seek', None)
    if seek is not None:
        try:
            seek(offset)
        except _UnsupportedOperation:
            pass
        else:
            offset = 0
    while offset > 0:
        chunk = fd.read(min(offset, chunksize))
        if not chunk:
            return
        offset -= len(chunk)
    while length > 0:
        chunk = fd.read(min(length, chunksize))
        if not chunk:
            break
        length -= len(chunk)
        yield chunk


def _parse_http_date(value):
    """Accept a single HTTP-date, including the two obsolete wire formats."""
    value = value.strip(' \t')
    if not value or len(value) > len('Wednesday, 01-Jan-00 00:00:00 GMT'):
        return None
    seconds = parse_date(value)
    if seconds is None:
        return None
    # Bottle also accepts trailing text and normalizes invalid calendar dates.
    try:
        utc = time.gmtime(seconds)
    except (OverflowError, OSError, ValueError):
        return None
    if any(value == _http_date(utc, style) for style in ('imf', 'rfc850', 'asctime')):
        return seconds
    return None


def _close_stream(stream):
    close = getattr(stream, 'close', None)
    if close is not None:
        close()


class _RangeBody:
    """Own the stream even if close() precedes the first iteration."""

    def __init__(self, stream, start, length):
        self.stream = stream
        self.chunks = iter_read_range(stream, start, length)

    def __iter__(self):
        return self

    def __next__(self):
        try:
            return next(self.chunks)
        except BaseException:
            # Includes EOF and failures during Bottle's initial read.
            self.close()
            raise

    def close(self):
        if self.stream is not None:
            stream, self.stream = self.stream, None
            self.chunks.close()
            _close_stream(stream)


def send_file(content, filename, size=None, timestamp=None):
    """Return a new Bottle response for a binary stream, such as a generated file.
    The response takes ownership of the stream. If construction fails, the
    caller may still need to close the stream. Close the response yourself
    if you discard it. Change headers on the returned response directly.

    Use a filename or a dotted extension for ``filename``. It determines
    Content-Type only. Supply the exact byte count as ``size`` to enable
    byte ranges for nonempty files. An omitted size disables ranges.

    Pass the modification time in Unix seconds as ``timestamp`` to enable
    If-Modified-Since for GET and HEAD. Otherwise Last-Modified uses the
    current time and the condition is ignored.

    If-None-Match suppresses the date check. An unchanged representation
    returns 304 before range selection. HEAD sends no body. For GET without
    If-Range, serve the first satisfiable byte range (206) or return 416
    if none is satisfiable. Other range units are ignored.
    """
    headers = {}
    ctype = get_mimetype(filename)

    if ctype.startswith('text/'):
        # We expect and assume all text files are encoded UTF-8. It's
        # user's job to ensure this is true.
        ctype += '; charset=UTF-8'

    # Set basic headers
    headers['Content-Type'] = ctype
    if size is not None:
        headers['Content-Length'] = size
    headers['Last-Modified'] = format_ts(timestamp)

    if (timestamp is not None and request.method in ('GET', 'HEAD')
            and 'HTTP_IF_NONE_MATCH' not in request.environ):
        modsince = _parse_http_date(request.environ.get('HTTP_IF_MODIFIED_SINCE', ''))
        if modsince is not None and modsince >= _floor(timestamp):
            _close_stream(content)
            headers['Date'] = format_ts()
            return HTTPResponse(status=304, **headers)

    if request.method == 'HEAD':
        _close_stream(content)
        # Bottle infers Content-Length: 0 from an empty string, even on HEAD.
        content = _BytesIO() if size is None else ''

    if size:
        headers['Accept-Ranges'] = 'bytes'

    ranges = request.environ.get('HTTP_RANGE', '')
    # Without a strong validator we cannot safely resume an If-Range request.
    if (request.method == 'GET' and size and 'HTTP_IF_RANGE' not in request.environ
            and ranges[:6].lower() == 'bytes='):
        # Bottle expects lowercase bytes= and skips unsatisfiable ranges.
        first = next(parse_range_header('bytes=' + ranges[6:], size), None)
        if first is None:
            _close_stream(content)
            error = HTTPError(416, "Request Range Not Satisfiable")
            error['Content-Range'] = 'bytes */%d' % size
            return error
        start, end = first
        headers['Content-Range'] = 'bytes %d-%d/%d' % (start, end - 1, size)
        headers['Content-Length'] = str(end - start)
        content = _RangeBody(content, start, end - start)
        return HTTPResponse(content, status=206, **headers)
    return HTTPResponse(content, **headers)

