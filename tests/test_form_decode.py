from io import BytesIO
from urllib.parse import urlencode

import bottle
import pytest
import webtest

from bottle_utils.form import FileField, Form, StringField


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
