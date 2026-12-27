HTTP helpers (``bottle_utils.http``)
====================================

Use :func:`~bottle_utils.http.send_file` to serve a binary stream without
writing a temporary file. For example, this route serves generated text::

    from io import BytesIO

    from bottle import Bottle
    from bottle_utils.http import send_file

    app = Bottle()

    @app.get('/report')
    def report():
        data = 'Résumé'.encode('utf-8')
        return send_file(BytesIO(data), 'report.txt', size=len(data))

Content type and size
---------------------

The final extension selects a type from ``MIME_TYPES``. You can also pass a
single dotted extension such as ``.pdf``. A bare ``.html`` therefore selects
``text/html``, even if you intended a hidden filename. Use a trusted filename
or extension when choosing how a browser should interpret the content.

Matching is case-sensitive. For example, ``archive.tar.gz`` uses ``gz`` and
``.config.json`` uses ``json``. Unknown or absent extensions, ``report.PDF``
and ``dir/.pdf`` fall back to ``DEFAULT_TYPE`` (``text/plain``). Text types
include ``charset=UTF-8``, so encode text before passing it to the helper.
The filename does not set Content-Disposition.

Supply the size in bytes. A known empty file has ``Content-Length: 0``.
With ``size=None``, the helper leaves the length unspecified and does not
scan the stream to calculate it. HEAD sends no body and omits Content-Length
when the size is unknown.

Conditional requests and byte ranges
-------------------------------------

HTTP dates use English names and GMT regardless of the application locale.
With an explicit modification timestamp (including zero), GET and HEAD
compare If-Modified-Since at whole-second precision. An unchanged file
returns 304 without a body before range processing. Omit the timestamp to
use the current time for Last-Modified and skip this comparison.

The parser accepts a single IMF-fixdate, RFC 850 or asctime date. Multiple
dates and legacy semicolon suffixes are ignored. Two-digit years follow
Bottle's date parser. Leap seconds are not supported. If-None-Match takes
precedence and disables the date check. The helper does not generate ETags
or evaluate If-None-Match itself.

For a known positive size, the response advertises ``Accept-Ranges: bytes``.

* GET with a satisfiable byte range returns 206 with Content-Range and
  the length of the selected bytes. For example, ``bytes=2-3`` selects two
  bytes. Only the first satisfiable range is served. Multipart responses
  are not supported.
* If Bottle finds no satisfiable byte range, the response is 416 with
  ``Content-Range: bytes */N``, where ``N`` is the full size.
* Other methods, unknown units, empty files and streams of unknown size
  ignore Range. If-Range also disables partial delivery because the helper
  has no strong validator. A normal GET then returns the full body with 200
  unless an earlier condition produced 304.

Cache control
-------------

:func:`~bottle_utils.http.no_cache` replaces Cache-Control with
``private, no-cache`` on ordinary responses and on an ``HTTPResponse`` or
``HTTPError`` returned or raised by the handler. This includes responses
from ``send_file()``, redirects and aborts.

Shared caches must not store the response. A private cache may store it
but must revalidate it before reuse. If storage must be prohibited, set
``Cache-Control: no-store`` directly instead of using this decorator.

The decorator acts when the handler returns or raises. A custom error
handler or middleware that later replaces the response must set the cache
policy on the new response.

Stream ownership
----------------

Pass a fresh stream positioned at the start. Do not close it in a
``with`` block around the return statement. Bottle may read it after the
handler returns.

If ``send_file()`` fails before returning a response, the stream may still
be open. The caller is responsible for closing it in that case.

The returned response owns the stream. HEAD, 304 and
416 close it immediately if it has a ``close()`` method. Streaming responses
release it on completion or when the WSGI server closes the iterator after
an error or early disconnect. If you discard the response before handing
it to Bottle, call ``response.close()`` yourself.

When you call :func:`~bottle_utils.http.iter_read_range` directly, you
remain responsible for closing the stream. Offsets are absolute on seekable
streams. Otherwise the iterator skips bytes from the current position.

Module contents
---------------

.. automodule:: bottle_utils.http
   :members:
