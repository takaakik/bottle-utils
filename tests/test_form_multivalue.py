from urllib.parse import urlencode

import bottle
import pytest
import webtest

from bottle_utils.form import (BooleanField, Form, LengthValidator, MultiValueField,
                               Required, SelectField, StringField)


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
