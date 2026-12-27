import time
from contextlib import ExitStack
from email.utils import parsedate_to_datetime
from io import BytesIO, UnsupportedOperation

import bottle
import pytest
from webtest import TestApp
from webtest import TestRequest as WSGIRequest

from bottle_utils.http import (format_ts, get_mimetype, iter_read_range,
                               no_cache, send_file)


@pytest.mark.usefixtures('bottle_context')
def test_no_cache():
    app = bottle.Bottle()
    app.config['catchall'] = False

    @app.get('/')
    @no_cache
    def index():
        return 'OK'

    response = TestApp(app).get('/', status=200)
    assert response.text == 'OK'
    assert response.headers['Cache-Control'] == 'private, no-cache'


@pytest.mark.parametrize('filename, expected', [
    ('index.html', 'text/html'),
    ('photo.jpg', 'image/jpeg'),
    ('report.pdf', 'application/pdf'),
    ('data.json', 'application/json'),
    ('.pdf', 'application/pdf'),
    ('.png', 'image/png'),
    ('.PDF', 'text/plain'),
    ('image.PNG', 'text/plain'),
    ('photo.JpG', 'text/plain'),
    ('pdf', 'text/plain'),
    ('.env', 'text/plain'),
    ('dir/.pdf', 'text/plain'),
    ('.config.json', 'application/json'),
    ('archive.tar.gz', 'application/gzip'),
    ('file.unknown', 'text/plain'),
    ('README', 'text/plain'),
])
def test_get_mimetype(filename, expected):
    assert get_mimetype(filename) == expected


@pytest.mark.parametrize('timestamp, expected', [
    (0, 'Thu, 01 Jan 1970 00:00:00 GMT'),
    (946684799, 'Fri, 31 Dec 1999 23:59:59 GMT'),
    (946684800.9999999, 'Sat, 01 Jan 2000 00:00:00 GMT'),
    (-0.5, 'Wed, 31 Dec 1969 23:59:59 GMT'),
])
def test_format_ts_utc(timestamp, expected):
    assert format_ts(timestamp) == expected


def test_format_ts_current_time():
    before = int(time.time())
    for value in (format_ts(), format_ts(None)):
        assert value.endswith(' GMT')
        assert before <= parsedate_to_datetime(value).timestamp() <= int(time.time())


DATA = b'\x00\xff\x80abc'
MODIFIED = 'Sat, 01 Jan 2000 00:00:00 GMT'


@pytest.fixture
def file_client(bottle_context):
    app = bottle.Bottle()
    app.config['catchall'] = False
    app.config['test.timestamp'] = 946684800
    with ExitStack() as streams:
        @app.route('/<filename>', method=['GET', 'POST'])
        def download(filename):
            data = {'hello.txt': b'hello', '.html': b'<p>Hi</p>',
                    'empty.png': b''}.get(filename, DATA)
            size = None if filename == 'stream.png' else len(data)
            factory = Pipe if filename == 'pipe.png' else BytesIO
            stream = streams.enter_context(factory(data))
            if filename == 'nonseek.png':
                stream = NonSeekable(stream)
            return send_file(stream, filename, size=size,
                             timestamp=app.config['test.timestamp'])

        yield TestApp(app)


@pytest.mark.parametrize('filename, body, content_type', [
    ('image.png', DATA, 'image/png'),
    ('.pdf', DATA, 'application/pdf'),
    ('.html', b'<p>Hi</p>', 'text/html; charset=UTF-8'),
    ('hello.txt', b'hello', 'text/plain; charset=UTF-8'),
])
def test_send_file_get(file_client, filename, body, content_type):
    response = file_client.get('/' + filename, status=200)
    assert response.body == body
    assert response.headers['Content-Type'] == content_type
    assert response.headers['Content-Length'] == str(len(body))
    assert response.headers['Last-Modified'] == MODIFIED
    assert response.headers['Accept-Ranges'] == 'bytes'
    assert 'Content-Disposition' not in response.headers


def test_send_file_unknown_size_ignores_range(file_client):
    # Capture WSGI headers before WebTest can infer the length from the body.
    sent = bottle.HeaderDict()

    def capture(environ, start_response):
        def start(status, headers, exc_info=None):
            sent.update(headers)
            return start_response(status, headers, exc_info)
        return file_client.app(environ, start)

    response = TestApp(capture).get('/stream.png', headers={'Range': 'bytes=1-2'},
                                    status=200)
    assert response.body == DATA
    assert 'Content-Length' not in sent
    assert 'Content-Range' not in sent
    assert 'Accept-Ranges' not in sent


def test_send_file_head(file_client):
    response = file_client.head('/image.png', status=200)
    assert response.body == b''
    assert response.headers['Content-Length'] == str(len(DATA))
    assert response.headers['Content-Type'] == 'image/png'
    assert response.headers['Last-Modified'] == MODIFIED


OLDER = 'Fri, 31 Dec 1999 23:59:59 GMT'
NEWER = 'Sat, 01 Jan 2000 00:00:01 GMT'
EPOCH = 'Thu, 01 Jan 1970 00:00:00 GMT'


@pytest.mark.parametrize('date', [
    MODIFIED,
    'Saturday, 01-Jan-00 00:00:00 GMT',
    'Sat Jan  1 00:00:00 2000',
])
def test_http_dates_independent_of_locale(file_client, monkeypatch, date):
    # Simulate localized names even on CI hosts with only the C locale.
    strftime = time.strftime

    def localized(fmt, *args):
        return strftime(fmt, *args).replace('Sat', 'Sam').replace('Jan', 'Janv')

    monkeypatch.setattr(time, 'strftime', localized)
    response = file_client.get('/image.png', headers={'If-Modified-Since': date},
                               status=304)
    assert response.body == b''
    assert format_ts(946684800) == MODIFIED
    assert file_client.get('/image.png').headers['Last-Modified'] == MODIFIED


@pytest.mark.parametrize('method, date, status', [
    ('get', '', 200),
    ('get', 'not a date', 200),
    ('get', OLDER, 200),
    ('get', MODIFIED, 304),
    ('get', NEWER, 304),
    ('get', MODIFIED + ', ' + NEWER, 200),
    ('get', MODIFIED + '; length=6', 200),
    ('get', MODIFIED + ' extra', 200),
    ('get', 'Sat, 32 Jan 2000 00:00:00 GMT', 200),
    ('get', '1 Jan 2000 9999999999999999:0:0', 200),
    ('get', 'Saturday, 01-Jan-00 00:00:00 GMT', 304),
    ('get', 'Sat Jan  1 00:00:00 2000', 304),
    ('head', MODIFIED, 304),
    ('head', OLDER, 200),
    ('post', MODIFIED, 200),
])
def test_send_file_if_modified_since(file_client, method, date, status):
    request = getattr(file_client, method)
    response = request('/image.png', headers={'If-Modified-Since': date}, status=status)
    assert response.body == (b'' if status == 304 or method == 'head' else DATA)
    assert 'Content-Range' not in response.headers
    if status == 304:
        assert 'Date' in response.headers
    else:
        assert response.headers['Last-Modified'] == MODIFIED
        assert response.headers['Content-Length'] == str(len(DATA))


@pytest.mark.parametrize('timestamp, date, status', [
    (None, 'Fri, 31 Dec 9999 23:59:59 GMT', 200),
    (0, EPOCH, 304),
    (946684800.75, MODIFIED, 304),
    (946684800.75, OLDER, 200),
    (-0.5, 'Wed, 31 Dec 1969 23:59:59 GMT', 304),
])
def test_send_file_timestamp_precision(file_client, timestamp, date, status):
    file_client.app.config['test.timestamp'] = timestamp
    response = file_client.get('/image.png', headers={'If-Modified-Since': date},
                               status=status)
    assert response.body == (b'' if status == 304 else DATA)
    if status == 200 and timestamp is not None:
        assert response.headers['Last-Modified'] == MODIFIED


@pytest.mark.parametrize('headers, status, body', [
    ({'If-None-Match': '"other"', 'If-Modified-Since': MODIFIED}, 200, DATA),
    ({'If-None-Match': '', 'If-Modified-Since': MODIFIED}, 200, DATA),
    ({'If-Modified-Since': MODIFIED, 'Range': 'bytes=1-2'}, 304, b''),
    ({'If-Modified-Since': NEWER, 'Range': 'bytes=6-'}, 304, b''),
    ({'If-Modified-Since': MODIFIED, 'Range': 'bytes=1-2',
      'If-Range': MODIFIED}, 304, b''),
    ({'If-Modified-Since': OLDER, 'Range': 'bytes=1-2'}, 206, DATA[1:3]),
    ({'If-None-Match': '"other"', 'If-Modified-Since': MODIFIED,
      'Range': 'bytes=1-2'}, 206, DATA[1:3]),
])
def test_send_file_preconditions(file_client, headers, status, body):
    response = file_client.get('/image.png', headers=headers, status=status)
    assert response.body == body
    if status == 206:
        assert response.headers['Content-Range'] == 'bytes 1-2/6'
        assert response.headers['Content-Length'] == '2'
    else:
        assert 'Content-Range' not in response.headers


@pytest.mark.parametrize('validator, byte_range', [
    ('"tag"', 'bytes=1-2'),
    ('W/"tag"', 'bytes=1-2'),
    (MODIFIED, 'bytes=1-2'),
    (OLDER, 'bytes=1-2'),
    ('invalid', 'bytes=1-2'),
    ('', 'bytes=1-2'),
    (MODIFIED, None),
    (MODIFIED, 'bytes=6-'),
])
def test_send_file_if_range(file_client, validator, byte_range):
    headers = {'If-Range': validator}
    if byte_range is not None:
        headers['Range'] = byte_range
    response = file_client.get('/image.png', headers=headers, status=200)
    assert response.body == DATA
    assert response.headers['Content-Length'] == str(len(DATA))
    assert response.headers['Last-Modified'] == MODIFIED
    assert response.headers['Accept-Ranges'] == 'bytes'
    assert response.headers['Content-Type'] == 'image/png'
    assert 'Content-Range' not in response.headers
    assert 'ETag' not in response.headers


@pytest.mark.parametrize('offset, length, expected', [
    (0, 6, [b'ab', b'cd', b'ef']),
    (2, 3, [b'cd', b'e']),
    (5, 1, [b'f']),
    (6, 1, []),
    (7, 1, []),
    (2, 0, []),
    (3, 9, [b'de', b'f']),
])
def test_iter_read_range(offset, length, expected):
    with BytesIO(b'abcdef') as stream:
        stream.seek(1)
        assert list(iter_read_range(stream, offset, length, chunksize=2)) == expected
        assert not stream.closed


def test_iter_read_range_short_reads():
    class ShortReader(BytesIO):
        def read(self, size=-1):
            return super().read(1 if size < 0 else min(size, 1))

    with ShortReader(b'abcdef') as stream:
        assert list(iter_read_range(stream, 2, 3)) == [b'c', b'd', b'e']
        assert stream.read() == b'f'


class NonSeekable:
    def __init__(self, stream, max_read=None):
        self.stream = stream
        self.close = stream.close
        self.max_read = max_read
        self.requests = []

    def read(self, size):
        self.requests.append(size)
        if self.max_read is not None:
            size = min(size, self.max_read)
        return self.stream.read(size)


@pytest.mark.parametrize('offset, length, chunksize', [
    (0, 3, 2),
    (1, 1, 1),
    (3, 2, 2),
    (5, 1, 1024 * 1024),
    (6, 1, 2),
    (7, 1, 2),
    (2, 0, 1),
    (4, 9, 2),
])
def test_iter_read_range_nonseekable(offset, length, chunksize):
    with BytesIO(DATA) as source, BytesIO(DATA) as reference:
        stream = NonSeekable(source)
        expected = list(iter_read_range(reference, offset, length, chunksize))
        assert list(iter_read_range(stream, offset, length, chunksize)) == expected
        assert all(0 < size <= chunksize for size in stream.requests)
        assert not source.closed
        assert source.tell() == min(reference.tell(), len(DATA))


class Pipe(BytesIO):
    def seek(self, offset, whence=0):
        raise UnsupportedOperation('not seekable')


def test_iter_read_range_unsupported_seek():
    with Pipe(b'abcdef') as stream:
        assert list(iter_read_range(stream, 2, 3)) == [b'cde']
        assert not stream.closed


def test_iter_read_range_short_skip_and_read():
    with BytesIO(b'abcdef') as source:
        stream = NonSeekable(source, max_read=1)
        assert list(iter_read_range(stream, 3, 2, chunksize=2)) == [b'd', b'e']
        assert source.read() == b'f'


def test_iter_read_range_eof_during_large_skip():
    with BytesIO(b'abc') as source:
        stream = NonSeekable(source)
        assert list(iter_read_range(stream, 10**12, 1, chunksize=2)) == []
        # Two reads consume the input, the third reports EOF. Stop there.
        assert stream.requests == [2, 2, 2]


@pytest.mark.parametrize('operation', ['seek', 'read'])
def test_iter_read_range_io_error(operation):
    def fail(size):
        raise OSError('I/O failure')

    with BytesIO(DATA) as source:
        stream = NonSeekable(source)
        setattr(stream, operation, fail)
        with pytest.raises(OSError, match='I/O failure'):
            list(iter_read_range(stream, 2, 1))


@pytest.mark.parametrize('chunksize', [0, -1])
def test_iter_read_range_invalid_chunksize(chunksize):
    with BytesIO(DATA) as stream:
        with pytest.raises(ValueError, match='chunksize'):
            list(iter_read_range(stream, 2, 1, chunksize))
        assert stream.tell() == 0


@pytest.mark.parametrize('filename, value, start, end', [
    ('image.png', 'bytes=0-0', 0, 0),
    ('image.png', 'bytes=2-3', 2, 3),
    ('image.png', 'bytes=5-5', 5, 5),
    ('image.png', 'bytes=5-99', 5, 5),
    ('image.png', 'bytes=0-5', 0, 5),
    ('image.png', 'bytes=2-', 2, 5),
    ('image.png', 'bytes=-2', 4, 5),
    ('image.png', 'bytes=-9', 0, 5),
    ('image.png', 'bytes=0-1,4-5', 0, 1),
    ('image.png', 'bytes=9-,3-', 3, 5),
    ('image.png', 'Bytes=2-3', 2, 3),
    ('nonseek.png', 'bytes=2-3', 2, 3),
    ('pipe.png', 'bytes=2-3', 2, 3),
])
def test_send_file_range(file_client, filename, value, start, end):
    response = file_client.get('/' + filename, headers={'Range': value}, status=206)
    assert response.body == DATA[start:end + 1]
    assert response.headers['Content-Length'] == str(end - start + 1)
    assert response.headers['Content-Range'] == f'bytes {start}-{end}/{len(DATA)}'
    assert response.headers['Accept-Ranges'] == 'bytes'
    assert response.headers['Content-Type'] == 'image/png'
    assert response.headers['Last-Modified'] == MODIFIED


@pytest.mark.parametrize('value', ['bytes=6-', 'bytes=-0', 'bytes=3-2', 'bytes=abc'])
def test_send_file_unsatisfiable_range(file_client, value):
    response = file_client.get('/image.png', headers={'Range': value}, status=416)
    assert response.headers['Content-Range'] == f'bytes */{len(DATA)}'
    assert response.headers['Content-Length'] == str(len(response.body))
    assert len(response.body) != len(DATA)


@pytest.mark.parametrize('method, value', [
    ('get', 'items=2-3'),
    ('head', 'bytes=2-3'),
    ('head', 'bytes=6-'),
    ('post', 'bytes=2-3'),
    ('post', 'bytes=6-'),
])
def test_send_file_ignored_range(file_client, method, value):
    request = getattr(file_client, method)
    response = request('/image.png', headers={'Range': value}, status=200)
    assert response.body == (b'' if method == 'head' else DATA)
    assert response.headers['Content-Length'] == str(len(DATA))
    assert 'Content-Range' not in response.headers
    assert response.headers['Accept-Ranges'] == 'bytes'
    assert response.headers['Content-Type'] == 'image/png'
    assert response.headers['Last-Modified'] == MODIFIED


def test_send_file_empty_ignores_range(file_client):
    response = file_client.get('/empty.png', headers={'Range': 'bytes=0-0'}, status=200)
    assert response.body == b''
    assert 'Content-Range' not in response.headers
    assert response.headers['Content-Type'] == 'image/png'
    assert response.headers['Last-Modified'] == MODIFIED


class TrackedStream(BytesIO):
    def __init__(self, data, fail_at=None):
        super().__init__(data)
        self.reads = self.closes = 0
        self.fail_at = fail_at

    def read(self, size=-1):
        self.reads += 1
        if self.reads == self.fail_at:
            raise OSError('read failed')
        # Force multiple chunks even for the small test payload.
        return super().read(min(size, 2))

    def close(self):
        self.closes += 1
        super().close()


def stream_app(stream, size=len(DATA)):
    app = bottle.Bottle()
    app.config['catchall'] = False

    @app.get('/')
    def download():
        return send_file(stream, 'image.png', size=size, timestamp=946684800)

    return app


@pytest.mark.parametrize('method, headers, status, body', [
    ('get', {}, 200, DATA),
    ('get', {'Range': 'bytes=1-4'}, 206, DATA[1:5]),
    ('head', {}, 200, b''),
    ('get', {'If-Modified-Since': MODIFIED}, 304, b''),
    ('get', {'Range': 'bytes=6-'}, 416, None),
])
@pytest.mark.usefixtures('bottle_context')
def test_send_file_closes_stream(method, headers, status, body):
    with TrackedStream(DATA) as stream:
        client = TestApp(stream_app(stream))
        response = getattr(client, method)('/', headers=headers, status=status)
        if body is not None:
            assert response.body == body
        if not body:
            assert stream.reads == 0
        assert stream.closed and stream.closes == 1


@pytest.mark.parametrize('headers', [{}, {'Range': 'bytes=0-4'}])
@pytest.mark.parametrize('consume_first', [False, True])
@pytest.mark.usefixtures('bottle_context')
def test_send_file_wsgi_early_close(headers, consume_first):
    with TrackedStream(DATA) as stream:
        environ = WSGIRequest.blank('/', headers=headers).environ
        result = stream_app(stream)(environ, lambda *args: None)
        try:
            if consume_first:
                assert next(iter(result)) == DATA[:2]
            assert not stream.closed
        finally:
            result.close()
        assert stream.closed and stream.closes == 1
        assert stream.reads <= 1


@pytest.mark.usefixtures('bottle_context')
def test_send_file_unstarted_range_body_close():
    with TrackedStream(DATA) as stream:
        app = bottle.Bottle()

        @app.get('/')
        def download():
            response = send_file(stream, 'image.png', size=len(DATA))
            response.close()
            response.close()
            return 'OK'

        TestApp(app).get('/', headers={'Range': 'bytes=1-4'}, status=200)
        assert stream.reads == 0
        assert stream.closed and stream.closes == 1


@pytest.mark.parametrize('headers', [{}, {'Range': 'bytes=0-4'}])
@pytest.mark.parametrize('fail_at', [1, 2])
@pytest.mark.usefixtures('bottle_context')
def test_send_file_read_error(headers, fail_at):
    with TrackedStream(DATA, fail_at=fail_at) as stream:
        with pytest.raises(OSError, match='read failed'):
            TestApp(stream_app(stream)).get('/', headers=headers)
        assert stream.closed and stream.closes == 1


@pytest.mark.parametrize('method, headers, status', [
    ('get', {}, 200),
    ('get', {'Range': 'bytes=1-4'}, 206),
    ('head', {}, 200),
    ('get', {'If-Modified-Since': MODIFIED}, 304),
    ('get', {'Range': 'bytes=6-'}, 416),
])
@pytest.mark.usefixtures('bottle_context')
def test_send_file_without_close(method, headers, status):
    class Reader:
        def read(self, size):
            return source.read(size)

    with BytesIO(DATA) as source:
        client = TestApp(stream_app(Reader()))
        response = getattr(client, method)('/', headers=headers, status=status)
        if status == 206:
            assert response.body == DATA[1:5]
        elif method == 'get' and status == 200:
            assert response.body == DATA


@pytest.mark.parametrize('method, size, expected', [
    ('GET', 0, '0'),
    ('HEAD', 0, '0'),
    ('GET', None, None),
    ('HEAD', None, None),
    ('HEAD', len(DATA), str(len(DATA))),
])
@pytest.mark.usefixtures('bottle_context')
def test_send_file_wsgi_content_length(method, size, expected):
    data = b'' if size == 0 else DATA
    with TrackedStream(data) as stream:
        sent = bottle.HeaderDict()

        def start_response(status, headers, exc_info=None):
            assert status.startswith('200 ')
            sent.update(headers)

        environ = WSGIRequest.blank('/', method=method,
                                    headers={'Range': 'bytes=0-1'}).environ
        result = stream_app(stream, size)(environ, start_response)
        try:
            assert stream.reads == 0
            assert sent.get('Content-Length') == expected
            assert 'Content-Range' not in sent
            assert b''.join(result) == (b'' if method == 'HEAD' else data)
        finally:
            if hasattr(result, 'close'):
                result.close()
        if method == 'HEAD':
            assert stream.reads == 0
        assert stream.closed and stream.closes == 1


def test_iter_read_range_partial_close_leaves_stream_open():
    with TrackedStream(DATA) as stream:
        chunks = iter_read_range(stream, 1, 4)
        assert next(chunks) == DATA[1:3]
        chunks.close()
        assert not stream.closed and stream.closes == 0


@pytest.fixture
def cache_app(bottle_context):
    app = bottle.Bottle()
    app.config['catchall'] = False
    return app


@pytest.mark.parametrize('body', [b'OK', {'result': 'OK'}])
def test_no_cache_regular_response(cache_app, body):
    @cache_app.get('/')
    @no_cache
    def index():
        bottle.response.set_header('Cache-Control', 'public, max-age=60')
        return body

    result = TestApp(cache_app).get('/', status=200)
    assert result.headers['Cache-Control'] == 'private, no-cache'
    assert (result.json if isinstance(body, dict) else result.body) == body


@pytest.mark.parametrize('raised', [False, True])
@pytest.mark.parametrize('status', [201, 403])
def test_no_cache_http_response(cache_app, raised, status):
    reply = (bottle.HTTPError(403, 'Denied') if status == 403 else
             bottle.HTTPResponse(b'created', status=201))
    reply.set_header('Cache-Control', 'public, max-age=60')
    reply.set_header('X-Test', 'preserved')

    @cache_app.get('/')
    @no_cache
    def index():
        if raised:
            raise reply
        return reply

    result = TestApp(cache_app).get('/', status=status)
    assert result.headers.getall('Cache-Control') == ['private, no-cache']
    assert result.headers['X-Test'] == 'preserved'
    assert result.content_length == len(result.body)
    if status == 201:
        assert result.body == b'created'
    else:
        assert 'Denied' in result.text


@pytest.mark.parametrize('status', [302, 403])
def test_no_cache_redirect_and_abort(cache_app, status):
    @cache_app.get('/')
    @no_cache
    def index():
        if status == 302:
            bottle.redirect('http://localhost:8080/next', code=302)
        bottle.abort(403, 'Denied')

    result = TestApp(cache_app).get('/', status=status)
    assert result.headers['Cache-Control'] == 'private, no-cache'
    if status == 302:
        assert result.location == 'http://localhost:8080/next'
    else:
        assert 'Denied' in result.text


@pytest.mark.parametrize('method, headers, status', [
    ('get', {}, 200),
    ('get', {'Range': 'bytes=1-3'}, 206),
    ('get', {'If-Modified-Since': MODIFIED}, 304),
    ('get', {'Range': 'bytes=6-'}, 416),
    ('head', {}, 200),
])
def test_no_cache_send_file(cache_app, method, headers, status):
    with TrackedStream(DATA) as stream:
        @cache_app.get('/')
        @no_cache
        def download():
            return send_file(stream, 'image.png', len(DATA), 946684800)

        result = getattr(TestApp(cache_app), method)('/', headers=headers, status=status)
        assert result.headers['Cache-Control'] == 'private, no-cache'
        assert stream.closed and stream.closes == 1
        if status == 416:
            assert result.headers['Content-Range'] == 'bytes */6'
            assert result.content_length == len(result.body)
            assert result.content_type == 'text/html'
        elif status == 304:
            assert result.body == b''
            assert 'Content-Range' not in result.headers
        else:
            expected = DATA[1:4] if status == 206 else DATA
            assert result.body == (b'' if method == 'head' else expected)
            assert result.content_type == 'image/png'
            assert result.content_length == len(expected)
            assert result.headers['Last-Modified'] == MODIFIED
            if status == 206:
                assert result.headers['Content-Range'] == 'bytes 1-3/6'


def test_no_cache_replacement_response(cache_app):
    error = bottle.HTTPError(403, 'Denied')

    @cache_app.get('/')
    @no_cache
    def index():
        raise error

    @cache_app.error(403)
    def replace(original):
        assert original is error
        assert original.headers['Cache-Control'] == 'private, no-cache'
        # A new response created after the decorator runs owns its headers.
        return bottle.HTTPResponse('replacement', status=403,
                                   headers={'Cache-Control': 'no-store'})

    result = TestApp(cache_app).get('/', status=403)
    assert result.text == 'replacement'
    assert result.headers['Cache-Control'] == 'no-store'


def test_no_cache_python_exception(cache_app):
    failure = ValueError('failed')

    @cache_app.get('/')
    @no_cache
    def index():
        raise failure

    with pytest.raises(ValueError) as caught:
        TestApp(cache_app).get('/')
    assert caught.value is failure


def test_no_cache_metadata():
    def example():
        """Example handler."""

    wrapped = no_cache(example)
    assert wrapped.__wrapped__ is example
    assert wrapped.__name__ == example.__name__
    assert wrapped.__doc__ == example.__doc__
