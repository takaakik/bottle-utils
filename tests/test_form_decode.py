from http.cookiejar import CookieJar
from io import BytesIO
from unittest.mock import Mock
from urllib.parse import urlencode

import bottle
import pytest
import webtest

from bottle_utils.csrf import csrf_protect, csrf_token
from bottle_utils.form import FileField, Form, MultiValueField, StringField
from bottle_utils.html import form as form_tag


class Entry(Form):
    title = StringField()
    名前 = StringField()
    attachment = FileField()


@pytest.mark.usefixtures('bottle_context')
@pytest.mark.parametrize('source', ['query', 'urlencoded', 'multipart'])
@pytest.mark.parametrize('text', ['ASCII', '日本語', '한국어', '中文', '🙂', 'café', 'Ã©', ''])
def test_request_binding(source, text):
    # WebTest requires ASCII multipart field names.
    key = 'title' if source == 'multipart' else '名前'
    app = bottle.Bottle()

    @app.route('/', method=['GET', 'POST'])
    def submit():
        req = bottle.request
        inputs = [req.query] if source == 'query' else [req.forms, req.POST]
        for data in inputs:
            before = list(data.allitems())
            assert data.recode_unicode is (source != 'multipart')
            decoded = data.decode()
            assert decoded.getall(key) == ['first', text]
            for mapping in (data, decoded):
                entry = Entry(mapping)
                assert entry.is_valid()
                assert entry.processed_data[key] == text
                if source == 'multipart' and data is req.POST:
                    assert entry.processed_data['attachment'] is req.files['attachment']
                else:
                    assert entry.attachment.value is None
            assert list(data.allitems()) == before
            assert data.recode_unicode is (source != 'multipart')
        return 'OK'

    client = webtest.TestApp(app)
    fields = [(key, 'first'), (key, text)]
    if source == 'query':
        client.get('/?' + urlencode(fields))
    elif source == 'multipart':
        client.post('/', fields, upload_files=[('attachment', 'test.txt', b'abc')])
    else:
        client.post('/', fields)


@pytest.mark.parametrize('mapping', [dict, bottle.MultiDict])
def test_other_mappings(mapping):
    data = mapping()
    assert Entry(data).名前.value is None
    data['名前'] = 'Ã©'
    assert Entry(data).名前.value == 'Ã©'


def test_manual_decoded_input(monkeypatch):
    data = bottle.FormsDict()
    data.recode_unicode = False
    data['名前'] = '日本語'
    monkeypatch.setattr(data, 'decode', lambda: pytest.fail('already decoded'))
    assert Entry(data).名前.value == '日本語'


def test_custom_encoding_and_upload():
    data = bottle.FormsDict()
    data.input_encoding = 'shift_jis'
    key = '名前'.encode('shift_jis').decode('latin1')
    data[key] = '東京'.encode('shift_jis').decode('latin1')
    upload = bottle.FileUpload(BytesIO(b'abc'), 'attachment', 'test.txt')
    data['attachment'] = upload
    entry = Entry(data)
    assert entry.名前.value == '東京'
    assert entry.attachment.value is upload
    assert data.recode_unicode and data.input_encoding == 'shift_jis'
    assert data['attachment'] is upload


@pytest.mark.usefixtures('bottle_context')
@pytest.mark.parametrize('body', [b'other=%FF', b'%FF=value', b'other=%FF&other=ok'])
def test_invalid_utf8(body):
    app = bottle.Bottle()

    @app.post('/')
    def submit():
        data = bottle.request.forms
        before = list(data.allitems())
        with pytest.raises(UnicodeDecodeError):
            Entry(data)
        assert list(data.allitems()) == before
        return 'OK'

    webtest.TestApp(app).post('/', body, content_type='application/x-www-form-urlencoded')


def test_unknown_encoding():
    data = bottle.FormsDict(title='abc')
    data.input_encoding = 'unknown-form-encoding'
    with pytest.raises(LookupError):
        Entry(data)


@pytest.mark.usefixtures('bottle_context')
def test_repeated_binding(monkeypatch):
    class Submission(Form):
        名前 = StringField()
        tags = MultiValueField()
        absent = MultiValueField()

    text = 'é/e\u0301\x00\t\r\n%+'
    tags = ['日本語', '', '한국어', '日本語']
    expected = {'名前': text, 'tags': tags, 'absent': []}
    app = bottle.Bottle()

    @app.post('/')
    def submit():
        raw = bottle.request.forms
        for data in (raw, raw.decode()):
            before = list(data.allitems())
            flag = data.recode_unicode
            decode = Mock(wraps=data.decode)
            monkeypatch.setattr(data, 'decode', decode)
            for count in (1, 2):
                form = Submission(data)
                assert form.名前.value == text
                for _ in range(2):
                    assert form.is_valid()
                    assert form.processed_data == expected
                form.名前.bind_value('再入力')
                assert form.is_valid()
                assert form.processed_data == dict(expected, 名前='再入力')
                assert decode.call_count == (count if data is raw else 0)
                assert list(data.allitems()) == before
                assert data.recode_unicode is flag
        return 'OK'

    webtest.TestApp(app).post('/', [('名前', text)] + [('tags', v) for v in tags])


URLENCODED = 'application/x-www-form-urlencoded'
MULTIPART = 'multipart/form-data; boundary=FormBoundary'


def multipart(parts):
    body = bytearray()
    for name, value, *filename in parts:
        body.extend(b'--FormBoundary\r\nContent-Disposition: form-data; name="')
        body.extend(name + b'"')
        if filename:
            body.extend(b'; filename="' + filename[0] + b'"')
            body.extend(b'\r\nContent-Type: application/octet-stream')
        body.extend(b'\r\n\r\n' + value + b'\r\n')
    return bytes(body) + b'--FormBoundary--\r\n'


def post_raw(client, body, content_type, status):
    # Bypass WebTest's multipart encoder, including for malformed headers.
    req = webtest.TestRequest.blank('/', method='POST', body=body,
                                    content_type=content_type)
    return client.do_request(req, status=status)


def decoded_input():
    try:
        data = bottle.request.POST
        if data.recode_unicode:
            data = data.decode()
    except UnicodeDecodeError:
        bottle.abort(400, 'Invalid form encoding')
    return data


@pytest.mark.usefixtures('bottle_context')
@pytest.mark.parametrize('body, expected', [
    (b'title=%E6%97%A5%E6%9C%AC', '日本'),
    (b'title=%252B', '%2B'),
    (b'title=%', '%'),
    (b'title=%A', '%A'),
    (b'title=%FF', None),
    (b'title=%E3%81', None),
    (b'%FF=value', None),
    (b'title=ok&other=%FF', None),
    (b'other=%FF', None),
    (b'title=%FF&title=ok', None),
])
def test_url_input_boundary(body, expected):
    app = bottle.Bottle()

    @app.post('/')
    def submit():
        if expected is None:
            with pytest.raises(UnicodeDecodeError):
                Entry(bottle.request.forms)
        entry = Entry(decoded_input())
        assert entry.is_valid()
        return entry.processed_data

    response = post_raw(webtest.TestApp(app), body, URLENCODED,
                        400 if expected is None else 200)
    if expected is not None:
        assert response.json['title'] == expected


@pytest.mark.usefixtures('bottle_context')
@pytest.mark.parametrize('parts', [
    [(b'title', b'\xff')],
    [(b'title', b'ok'), (b'other', b'\xff')],
    [(b'\xff', b'abc')],
    None,
])
def test_malformed_multipart_before_binding(parts):
    app = bottle.Bottle()
    bound = []

    @app.post('/')
    def submit():
        data = decoded_input()
        bound.append(Entry(data))
        return 'OK'

    content_type = MULTIPART if parts else 'multipart/form-data'
    post_raw(webtest.TestApp(app), multipart(parts or []), content_type, 400)
    assert not bound


@pytest.mark.usefixtures('bottle_context')
def test_upload_streams():
    app = bottle.Bottle()
    files = [('日本語.bin', bytes(range(256))), ('empty.bin', b'')]

    @app.post('/')
    def submit():
        data = bottle.request.POST
        uploads = data.getall('attachment')
        assert len(uploads) == len(files)
        try:
            for index, (name, content) in enumerate(files):
                upload = uploads[index]
                assert isinstance(upload, bottle.FileUpload)
                assert upload.raw_filename == name
                stream = upload.file
                stream.seek(min(1, len(content)))
                position = stream.tell()
                upload.file = Mock(wraps=stream)
                try:
                    manual = bottle.FormsDict(attachment=upload)
                    assert Entry(manual).attachment.value is upload
                    for mapping in (data, data.decode()):
                        entry = Entry(mapping)
                        assert entry.is_valid()
                        assert entry.processed_data['名前'] == '日本'
                        assert entry.processed_data['attachment'] is uploads[-1]
                        assert mapping.getall('attachment')[index] is upload
                    upload.file.read.assert_not_called()
                    upload.file.close.assert_not_called()
                    assert not stream.closed and stream.tell() == position
                finally:
                    upload.file = stream
                stream.seek(0)
                assert stream.read() == content
        finally:
            for upload in uploads:
                upload.file.close()
        return 'OK'

    parts = [('名前'.encode(), '日本'.encode())]
    parts.extend((b'attachment', content, name.encode()) for name, content in files)
    post_raw(webtest.TestApp(app), multipart(parts), MULTIPART, 200)


@pytest.mark.usefixtures('bottle_context')
@pytest.mark.parametrize('kind, token_state, status', [
    ('url', 'valid', 200),
    ('multipart', 'valid', 200),
    ('upload', 'valid', 200),
    ('url', 'missing', 403),
    ('multipart', 'wrong', 403),
    ('bad-url', 'valid', 400),
    ('bad-url', 'wrong', 403),
    ('bad-multipart', 'valid', 'parser-error'),
    ('bad-multipart', 'no-cookie', 403),
])
def test_csrf_input_order(kind, token_state, status):
    # Surface parser exceptions to the test instead of testing a default 500.
    app = bottle.Bottle()
    app.config['catchall'] = False
    app.config['csrf.secret'] = 'test-only'
    entered = []
    bound = []

    @app.get('/')
    @csrf_token
    def page():
        return form_tag(method='POST', action='/', csrf=True) + '</form>'

    @app.post('/')
    @csrf_protect
    def submit():
        entered.append(True)
        data = decoded_input()
        assert data['_csrf_token'] == token
        entry = Entry(data)
        bound.append(entry)
        assert entry.is_valid()
        assert entry.processed_data['title'] == '日本'
        if kind == 'upload':
            upload = bottle.request.files['attachment']
            with upload.file:
                assert entry.processed_data['attachment'] is upload
                assert upload.file.read() == b'\xff'
        return 'OK'

    client = webtest.TestApp(app, cookiejar=CookieJar())
    token = client.get('/').form['_csrf_token'].value
    cookie = client.cookies['_csrf_token']
    if token_state == 'no-cookie':
        client.cookiejar.clear()
    parts = [(b'title', b'\xff' if kind.startswith('bad-') else '日本'.encode())]
    if token_state != 'missing':
        submitted = b'wrong' if token_state == 'wrong' else token.encode()
        parts.append((b'_csrf_token', submitted))
    if kind == 'upload':
        parts.append((b'attachment', b'\xff', b'file.bin'))
    if kind.endswith('url'):
        post_raw(client, urlencode(parts).encode(), URLENCODED, status)
    elif status == 'parser-error':
        # Accept either a parser exception or a native HTTP 400 from Bottle.
        try:
            post_raw(client, multipart(parts), MULTIPART, 400)
        except UnicodeDecodeError as error:
            assert b'\xff' in error.object
    else:
        post_raw(client, multipart(parts), MULTIPART, status)
    assert bool(entered) == (token_state == 'valid' and kind != 'bad-multipart')
    assert bool(bound) == (status == 200)
    if status == 200:
        assert client.cookies['_csrf_token'] != cookie
    elif status == 403:
        assert '_csrf_token' not in client.cookies
