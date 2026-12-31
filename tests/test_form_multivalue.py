from contextlib import ExitStack
from http.cookiejar import CookieJar
from unittest.mock import patch
from urllib.parse import urlencode

import bottle
import pytest
import webtest

from bottle_utils.csrf import csrf_protect, csrf_token, csrf_tag
from bottle_utils.form import (BooleanField, Form, LengthValidator, MultiValueField,
                               Required, SelectField, StringField, ValidationError,
                               Validator)


class Choices(Form):
    tags = MultiValueField()


@pytest.mark.parametrize('raw, expected', [
    (None, []), ('', ['']), ('日本語', ['日本語']), ([], []),
    (['a', '', 'a'], ['a', '', 'a']),
])
def test_dict_binding(raw, expected):
    form = Choices({'tags': raw})
    assert form.tags.value == expected
    assert form.is_valid()
    assert form.processed_data == {'tags': expected}
    assert form.tags.value is not raw
    assert form.processed_data['tags'] is not form.tags.value


@pytest.mark.parametrize('mapping', [bottle.MultiDict, bottle.FormsDict])
def test_multidict_binding(mapping):
    class Mixed(Choices):
        title = StringField()
        enabled = BooleanField()
        mode = SelectField(choices=[('last', 'Last')])

    data = mapping()
    for key in ['tags', 'title', 'enabled', 'mode']:
        for value in ['on', '', 'on', 'last']:
            data.append(key, value)
    form = Mixed(data)
    assert form.is_valid()
    assert form.processed_data == dict(tags=['on', '', 'on', 'last'],
                                       title='last', enabled=False, mode='last')
    form.processed_data['tags'].clear()
    assert form.is_valid()
    assert form.processed_data['tags'] == ['on', '', 'on', 'last']
    form.tags.value.clear()
    assert data.getall('tags') == ['on', '', 'on', 'last']


def test_list_validators_and_rebinding():
    class Limited(Form):
        tags = MultiValueField(validators=[Required(), LengthValidator(max_len=2)])

    assert not Limited().tags.is_value_bound
    form = Limited({})
    assert form.tags.is_value_bound and form.tags.value == []
    assert not form.is_valid()
    assert form.tags.error == 'This field is required'
    form.tags.bind_value('long string')
    assert form.is_valid()
    assert form.processed_data['tags'] == ['long string']
    form.tags.bind_value(['a', 'b', 'c'])
    assert not form.is_valid()
    assert form.processed_data == {}
    form.tags.bind_value([''])
    assert form.is_valid()
    assert form.processed_data['tags'] == ['']


@pytest.mark.usefixtures('bottle_context')
@pytest.mark.parametrize('method', ['GET', 'POST', 'multipart'])
@pytest.mark.parametrize('values', [[], ['日本語'], ['한국어', '', '中文🙂', '한국어']])
def test_request_values(method, values):
    app = bottle.Bottle()

    @app.route('/', method=['GET', 'POST'])
    def submit():
        req = bottle.request
        source = req.query if method == 'GET' else req.forms
        before = list(source.allitems())
        for data in (source, source.decode()):
            form = Choices(data)
            assert form.is_valid()
            assert form.processed_data['tags'] == values
        assert list(source.allitems()) == before
        return 'OK'

    client = webtest.TestApp(app)
    pairs = [('tags', value) for value in values]
    if method == 'GET':
        client.get('/?' + urlencode(pairs))
    elif method == 'POST':
        client.post('/', pairs)
    else:
        client.post('/', pairs + [('other', 'x')], content_type='multipart/form-data')


@pytest.mark.usefixtures('bottle_context')
def test_checkbox_group_and_multiple_select():
    class Preferences(Choices):
        colors = MultiValueField()

    app = bottle.Bottle()

    @app.get('/')
    def show():
        return """
        <form method="post">
          <input type="checkbox" name="tags" value="one" checked>
          <input type="checkbox" name="tags" value="two">
          <input type="checkbox" name="tags" value="three" checked>
          <select multiple name="colors">
            <option selected>red</option>
            <option>green</option>
            <option selected>blue</option>
          </select>
        </form>
        """

    @app.post('/')
    def submit():
        form = Preferences(bottle.request.forms)
        assert form.is_valid()
        return form.processed_data

    result = webtest.TestApp(app).get('/').form.submit()
    assert result.json == {'tags': ['one', 'three'], 'colors': ['red', 'blue']}


def test_initial_value_and_shallow_binding():
    class Initial(Form):
        tags = MultiValueField(value=lambda: ['initial'])

    a, b = Initial(), Initial()
    assert not a.tags.is_value_bound
    assert a.tags.processed_value is None
    a.tags.value.clear()
    assert b.tags.value == ['initial']
    assert Initial({}).tags.value == []

    nested = ['a']
    source = [nested]
    a.tags.bind_value(source)
    assert a.tags.value is not source
    assert a.is_valid()
    assert a.tags.value[0] is a.processed_data['tags'][0] is nested


@pytest.mark.parametrize('mapping', [dict, bottle.MultiDict, bottle.FormsDict])
def test_inherited_form_isolation(mapping):
    class Child(Choices):
        pass

    original = ['one', 'two']
    data = mapping()
    if mapping is dict:
        data['tags'] = original.copy()
    else:
        for item in original:
            data.append('tags', item)

    parent, child = Choices(data), Child(data)
    parent.tags.value.append('three')
    parent.tags.value.remove('one')
    assert parent.is_valid()
    result = parent.processed_data['tags']
    assert result == ['two', 'three']
    result[0] = 'changed'
    result.extend(['four', 'five'])
    assert parent.tags.value == ['two', 'three']
    assert parent.is_valid()
    assert parent.processed_data == {'tags': ['two', 'three']}
    child.tags.bind_value(['child'])
    assert child.is_valid()
    child.processed_data['tags'].clear()
    assert child.tags.value == ['child']
    assert parent.tags.value == ['two', 'three']
    assert (data['tags'] if mapping is dict else data.getall('tags')) == original
    for form in (Choices(data), Child(data)):
        assert form.is_valid()
        assert form.processed_data == {'tags': original}


@pytest.mark.parametrize('item', ['   ', None, False, 0, '0'])
def test_required_checks_collection(item):
    class Selected(Form):
        tags = MultiValueField(validators=[Required()])

    form = Selected({'tags': [item]})
    assert form.is_valid()
    assert form.processed_data == {'tags': [item]}
    assert type(form.processed_data['tags'][0]) is type(item)


@pytest.mark.parametrize('failure', ['before', 'validator', 'after'])
def test_processing_order_and_recovery(failure):
    calls = []

    class TracedField(MultiValueField):
        def parse(self, value):
            calls.append(('parse', value.copy()))
            return super().parse(value)

    class Check(Validator):
        def validate(self, value):
            calls.append(('validator', value.copy()))
            if failure == 'validator':
                raise ValidationError('invalid')

    class Processed(Form):
        tags = TracedField(validators=[Required(), Check()],
                           messages={'invalid': 'Invalid selection'})

        def preprocess_tags(self, value):
            calls.append(('before', value.copy()))
            if failure == 'before':
                raise ValidationError('invalid')
            return [item.strip() for item in value]

        def postprocess_tags(self, value):
            calls.append(('after', value.copy()))
            if failure == 'after':
                raise ValidationError('invalid')
            value.append('done')
            return value

    raw = [' red ', 'blue']
    clean = ['red', 'blue']
    steps = [('before', raw), ('parse', clean), ('validator', clean), ('after', clean)]
    form = Processed({'tags': raw.copy()})
    assert not form.is_valid()
    assert calls == steps[:{'before': 1, 'validator': 3, 'after': 4}[failure]]
    assert form.tags.error == 'Invalid selection'
    assert form.processed_data == {}

    failure = None
    for _ in range(2):
        calls.clear()
        assert form.is_valid()
        assert calls == steps
        assert form.tags.value == raw
        assert form.tags.error == ''
        assert form.processed_data == {'tags': ['red', 'blue', 'done']}

    calls.clear()
    form.tags.bind_value([])
    assert not form.is_valid()
    assert calls == [('before', []), ('parse', [])]
    assert form.tags.error == 'This field is required'
    assert form.processed_data == {}


def test_item_count_messages():
    class Pair(Form):
        tags = MultiValueField(validators=[LengthValidator(2, 2)],
                               messages={'min_len': 'Choose at least {len} items',
                                         'max_len': 'Choose at most {len} items'})

    form = Pair({'tags': ['long string']})
    assert not form.is_valid()
    assert form.tags.error == 'Choose at least 2 items'
    form.tags.bind_value(['a', 'b', 'c'])
    assert not form.is_valid()
    assert form.tags.error == 'Choose at most 2 items'
    form.tags.bind_value(['a', 'a'])
    assert form.is_valid()
    assert form.processed_data == {'tags': ['a', 'a']}


@pytest.mark.usefixtures('bottle_context')
@pytest.mark.parametrize('encoding', ['application/x-www-form-urlencoded', 'multipart/form-data'])
@pytest.mark.parametrize('count', [0, 1, 2])
def test_html_controls(encoding, count):
    class Preferences(Choices):
        colors = MultiValueField()
        names = MultiValueField()
        title = StringField()

    app = bottle.Bottle()
    app.config['csrf.secret'] = 'test-only'

    @app.get('/')
    @csrf_token
    def show():
        first = 'checked' if count else ''
        second = 'checked' if count == 2 else ''
        return f"""
        <form action="/" method="post" enctype="{encoding}">
          {csrf_tag()}
          <input name="names" value="日本">
          <input type="hidden" name="names" value="">
          <input name="names" value="日本">
          <input name="title" value="first">
          <input name="title" value="last">
          <input type="checkbox" name="tags" value="one" {first}>
          <input type="checkbox" name="tags" value="two" {second}>
          <select multiple name="colors">
            <option value="赤" {'selected' if count else ''}>Red</option>
            <option value="青" {'selected' if count == 2 else ''}>Blue</option>
          </select>
        </form>
        """

    @app.post('/')
    @csrf_protect
    def submit():
        assert bottle.request.content_type.startswith(encoding)
        data = bottle.request.forms
        before = list(data.allitems())
        form = Preferences(data)
        assert form.is_valid()
        form.names.value.clear()
        assert list(data.allitems()) == before
        return form.processed_data

    client = webtest.TestApp(app, cookiejar=CookieJar())
    result = client.get('/').form.submit()
    assert result.json == dict(names=['日本', '', '日本'], title='last',
                               tags=['one', 'two'][:count], colors=['赤', '青'][:count])


@pytest.mark.usefixtures('bottle_context')
def test_repeated_uploads():
    app = bottle.Bottle()
    payloads = [b'\x00\xff', b'', b'last']

    @app.post('/')
    def submit():
        uploads = bottle.request.files.getall('tags')
        with ExitStack() as stack:
            streams = [stack.enter_context(upload.file) for upload in uploads]
            assert len(uploads) == len(payloads)
            assert all(isinstance(upload, bottle.FileUpload) for upload in uploads)
            with ExitStack() as watchers:
                calls = [watchers.enter_context(patch.object(stream, name,
                                                             wraps=getattr(stream, name)))
                         for stream in streams for name in ('read', 'close')]
                for data in (bottle.request.files, bottle.request.POST):
                    form = Choices(data)
                    assert form.is_valid()
                    items = form.processed_data['tags']
                    assert len(items) == len(uploads)
                    assert all(a is b for a, b in zip(items, uploads))
                for call in calls:
                    call.assert_not_called()
            assert [stream.read() for stream in streams] == payloads
        return 'OK'

    files = [('tags', f'{i}.bin', content) for i, content in enumerate(payloads)]
    webtest.TestApp(app).post('/', upload_files=files)
