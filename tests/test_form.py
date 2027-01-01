# -*- coding: utf-8 -*-

"""
test_form.py: Unit tests for ``bottle_utils.form`` module

Bottle Utils
2014 Outernet Inc <hello@outernet.is>
All rights reserved

Licensed under BSD license. See ``LICENSE`` file in the source directory.
"""

import gettext
import math
import re
from decimal import Decimal
from unittest import mock

import bottle
import pytest
import webtest

import bottle_utils.form as mod
from bottle_utils.csrf import csrf_protect, csrf_token
from bottle_utils.html import form as form_tag
from bottle_utils.i18n import I18NPlugin


class TestValidator(object):

    @mock.patch.object(mod.Validator, 'validate')
    def test_success(self, validate):
        validator = mod.Validator()
        try:
            validator('test')
        except Exception as exc:
            pytest.fail('Should not raise: {0}'.format(exc))

    @mock.patch.object(mod.Validator, 'validate')
    def test_fail(self, validate):
        err_msg = 'error message'
        validate.side_effect = mod.ValidationError(err_msg, {})
        validator = mod.Validator()
        with pytest.raises(mod.ValidationError):
            validator('test')

    def test_validator_message_override(self):
        """
        This is a regression test that verifies the message override provided
        via constructor argument won't affect the other instances or the class
        itself.
        """
        v1 = mod.Validator(messages={'foo': 'bar'})
        v2 = mod.Validator(messages={'bar': 'baz'})
        assert v1.messages != v2.messages
        assert mod.Validator.messages == {}


class TestField(object):

    def test_order(self):
        field1 = mod.Field()
        field2 = mod.Field()
        field3 = mod.Field()
        assert field2._order == field1._order + 1
        assert field3._order == field2._order + 1

    def test_bind(self):
        class CustomField(mod.Field):
            def __init__(self, label, validators, something, **kwargs):
                self.something = something
                super(CustomField, self).__init__(label, validators, **kwargs)

        field1 = CustomField('label', validators=[], something='this')
        field2 = CustomField('label', validators=[], something='that')
        bound_field1 = field1.bind('field1')
        bound_field2 = field2.bind('field2')
        assert bound_field1.name == 'field1'
        assert bound_field2.name == 'field2'
        assert not bound_field1.is_value_bound
        assert not bound_field2.is_value_bound
        assert bound_field1.something == 'this'
        assert bound_field2.something == 'that'
        bound_field1.value = 'test'
        assert bound_field2.value is None

    def test_bind_value(self):
        field = mod.Field('test', name='alreadybound')
        field.bind_value('val')
        assert field.is_value_bound
        assert field.value == 'val'

    @mock.patch.object(mod.Field, 'parse')
    def test_is_valid_parse_fail(self, parse):
        value = 42
        parse.side_effect = ValueError('test')
        field = mod.Field('label', name='alreadybound')
        field.bind_value(value)
        assert not field.is_valid()
        assert isinstance(field._error, mod.ValidationError)
        assert field._error.message == 'generic'
        assert field._error.params == {'value': value}

    @mock.patch.object(mod.Field, 'parse')
    def test_is_valid_no_validators(self, parse):
        parse.side_effect = lambda x: x
        field = mod.Field('label', name='alreadybound')
        field.bind_value('test')
        assert field.is_valid()

    @mock.patch.object(mod.Field, 'parse')
    def test_is_valid_validator_success(self, parse):
        parse.side_effect = lambda x: x
        mocked_validator = mock.Mock()
        mocked_validator.messages = {}
        field = mod.Field('label',
                          name='alreadybound',
                          validators=[mocked_validator])
        field.bind_value('test')
        assert field.is_valid()
        mocked_validator.assert_called_once_with('test')

    @mock.patch.object(mod.Field, 'parse')
    def test_is_valid_validator_fail(self, parse):
        parse.side_effect = lambda x: x
        mocked_validator = mock.Mock()
        mocked_validator.messages = {}
        error = mod.ValidationError('failure', {})
        mocked_validator.side_effect = error
        field = mod.Field('label',
                          name='alreadybound',
                          validators=[mocked_validator])
        field.bind_value('test')
        assert not field.is_valid()
        mocked_validator.assert_called_once_with('test')
        assert field._error == error

    def test_field_collects_validator_messages(self):
        mocked_validator1 = mock.Mock()
        mocked_validator1.messages = {'foo': 'bar'}
        mocked_validator2 = mock.Mock()
        mocked_validator2.messages = {'bar': 'baz'}
        field = mod.Field('label',
                          name='field',
                          validators=[mocked_validator1, mocked_validator2])
        assert 'foo' in field.messages
        assert 'bar' in field.messages


class TestStringField(object):

    def test_parse(self):
        field = mod.StringField('label', name='alreadybound')
        assert field.parse(None) == ''
        assert field.parse(3) == '3'
        assert field.parse('str') == 'str'


class TestIntegerfield(object):

    def test_parse(self):
        field = mod.IntegerField(name='alreadybound')
        assert field.parse(None) is None
        assert field.parse('321') == 321
        with pytest.raises(ValueError):
            field.parse('str')


class TestBooleanFieldIntegration(object):

    def test_is_valid(self):
        field = mod.BooleanField('label', value='val', name='alreadybound')
        for val in (None, '', 'another', 'val'):
            field.bind_value(val)
            assert field.is_valid()

        field2 = mod.BooleanField('label',
                                  name='alreadybound',
                                  value='val',
                                  validators=[mod.Required()])
        field2.bind_value(None)
        assert not field2.is_valid()

        field2.bind_value('')
        assert not field2.is_valid()

        field2.bind_value('another')
        assert not field2.is_valid()

        field2.bind_value('val')
        assert field2.is_valid()


class TestSelectFieldIntegration(object):

    def test_is_valid(self):
        choices = (
            (None, '---'),
            (1, 'first'),
            (2, 'second')
        )
        field = mod.SelectField('label', name='alreadybound', choices=choices)
        assert field.choices is choices

        field.bind_value(None)
        assert field.is_valid()

        field.bind_value('1')
        assert field.is_valid()
        assert field.processed_value == '1'

        field.bind_value('3')
        assert not field.is_valid()

        field2 = mod.SelectField('label',
                                 name='alreadybound',
                                 choices=choices,
                                 validators=[mod.Required()])

        field2.bind_value(None)
        assert not field2.is_valid()

        field2.bind_value('1')
        assert field2.is_valid()

        field2.bind_value('3')
        assert not field2.is_valid()


@pytest.fixture()
def form_cls():
    class FormCls(mod.Form):
        field1 = mod.Field('Field 1')
        field2 = mod.Field('Field 2')
        test = 'fake'
        again = 3
    return FormCls


class TestForm(object):

    @mock.patch.object(mod.Field, 'bind_value')
    @mock.patch.object(mod.DormantField, 'bind')
    def test__bind(self, bind, bind_value, form_cls):
        bind.side_effect = lambda x: x
        form = form_cls()
        assert form.field1 == 'field1'
        assert form.field2 == 'field2'

        mocked_field = mock.Mock()
        bind.side_effect = lambda x: mocked_field
        form = form_cls({'field1': 1, 'field2': 2})
        mocked_field.bind_value.assert_has_calls([mock.call(2), mock.call(1)],
                                                 any_order=True)

    def test_fields(self, form_cls):
        form = form_cls({})
        assert form.fields == {'field1': form.field1, 'field2': form.field2}

    def test_fields_order(self, form_cls):
        form = form_cls()
        fields = list(form.fields.items())
        assert fields[0][1].name == 'field1'
        assert fields[1][1].name == 'field2'

    def test_is_valid_success(self, form_cls):
        mocked_field = mock.Mock()
        mocked_field.value = 3
        preprocessor = mock.Mock()
        preprocessor.return_value = 'preprocessed'
        postprocessor = mock.Mock()
        postprocessor.return_value = 'postprocessed'

        form = form_cls({'field_name': 3})
        form.preprocess_field_name = preprocessor
        form.postprocess_field_name = postprocessor
        fields_dict = {'field_name': mocked_field}
        with mock.patch.object(mod.Form, 'fields', fields_dict):
            assert form.is_valid()

        preprocessor.assert_called_once_with(3)
        mocked_field.is_valid.assert_called_once_with()
        postprocessor.assert_called_once_with('preprocessed')
        assert form.processed_data['field_name'] == 'postprocessed'
        assert mocked_field.value == 3

    def test_is_valid_field_fail(self, form_cls):
        mocked_field = mock.Mock()
        mocked_field.value = 3
        error = mod.ValidationError('has error', {'value': 3})

        def fail_validation():
            mocked_field._error = error
            return False

        mocked_field.is_valid.side_effect = fail_validation
        form = form_cls({'field1': 3})
        fields_dict = {'field1': mocked_field}
        with mock.patch.object(mod.Form, 'fields', fields_dict):
            assert not form.is_valid()

        mocked_field.is_valid.assert_called_once_with()
        assert mocked_field._error == error

    def test_is_valid_preprocessor_fail(self, form_cls):
        preprocessor = mock.Mock()
        error = mod.ValidationError('failure', {'value': 3})
        preprocessor.side_effect = error

        mocked_field = mock.Mock()
        mocked_field.value = 3
        form = form_cls({'field_name': 3})
        form.preprocess_field1 = preprocessor

        fields_dict = {'field1': mocked_field}
        with mock.patch.object(mod.Form, 'fields', fields_dict):
            assert not form.is_valid()

        assert mocked_field._error == error
        assert not mocked_field.is_valid.called
        preprocessor.assert_called_once_with(3)

    def test_is_valid_postprocessor_fail(self, form_cls):
        postprocessor = mock.Mock()
        error = mod.ValidationError('failure', {'value': 3})
        postprocessor.side_effect = error

        mocked_field = mock.Mock()
        mocked_field.value = 3
        form = form_cls({'field1': 3})
        form.postprocess_field1 = postprocessor

        fields_dict = {'field1': mocked_field}
        with mock.patch.object(mod.Form, 'fields', fields_dict):
            assert not form.is_valid()

        assert mocked_field._error == error
        mocked_field.is_valid.assert_called_once_with()
        postprocessor.assert_called_once_with(3)

    @mock.patch.object(mod.Form, 'validate')
    def test_is_valid_form_level_validate_fails(self, validate, form_cls):
        error = mod.ValidationError('dependency issue', {})
        validate.side_effect = error
        form = form_cls({})

        with mock.patch.object(mod.Form, 'fields', {}):
            assert not form.is_valid()

        validate.assert_called_once_with()
        assert form._error == error

    def test_form_error_messages(self, form_cls):
        form = form_cls({})
        form.field1.messages = {'foo': 'bar'}
        form.field2.messages = {'bar': 'baz'}
        assert form.field_errors == form.field_messages == {
            'field1': {'foo': 'bar'},
            'field2': {'bar': 'baz'},
        }


@pytest.mark.usefixtures('bottle_context')
def test_form_integration():

    class SomeForm(mod.Form):
        name = mod.StringField('Name', validators=[mod.Required()])
        age = mod.IntegerField('Age', validators=[mod.Required()])
        info = mod.StringField('Info')
        accept_terms = mod.BooleanField('Accept Terms',
                                        validators=[mod.Required()],
                                        value='terms_ok')

    app = bottle.Bottle()

    @app.post('/')
    def submit():
        form = SomeForm(bottle.request.forms)
        if form.is_valid():
            return dict(data=form.processed_data)
        return dict(errors={name: str(getattr(form, name).error)
                            for name in form.fields})

    client = webtest.TestApp(app)
    assert client.post('/').json == {'errors': {
        'name': 'This field is required',
        'age': 'This field is required',
        'accept_terms': 'This field is required',
        'info': '',
    }}
    data = {'name': 'test', 'age': '99', 'accept_terms': 'terms_ok'}
    assert client.post('/', data).json == {'data': {
        'name': 'test', 'age': 99, 'info': '', 'accept_terms': True,
    }}


@pytest.mark.parametrize('field, value, expected', [
    (mod.StringField(validators=[mod.Required()]), '   ', 'This field is required'),
    (mod.IntegerField(), 'bad', 'Invalid value for this field'),
    (mod.FloatField(), 'bad', 'Invalid value for this field'),
    (mod.DateField(), 'bad', 'bad does not look like a valid date'),
    (mod.IntegerField(validators=[mod.InRangeValidator(1, 5)]), '0', '0 is too small'),
    (mod.IntegerField(validators=[mod.InRangeValidator(1, 5)]), '6', '6 is too large'),
    (mod.StringField(validators=[mod.LengthValidator(2, 4)]), 'x', 'Must be at least 2 long'),
    (mod.StringField(validators=[mod.LengthValidator(2, 4)]), 'abcde', 'Must not be longer than 4'),
    (mod.PasswordField(validators=[mod.RegexValidator("[0-9]+")]), "secret", "Invalid format"),
    (mod.StringField(validators=[mod.Required()], messages={'required': 'Missing: {value}'}),
     '', 'Missing: (empty)'),
])
@pytest.mark.usefixtures('bottle_context')
def test_field_error_without_i18n(field, value, expected):
    class InputForm(mod.Form):
        item = field

    app = bottle.Bottle()

    @app.post('/')
    def submit():
        form = InputForm(bottle.request.forms)
        return dict(valid=form.is_valid(), error=str(form.item.error),
                    translated=hasattr(bottle.request, 'gettext'))

    assert webtest.TestApp(app).post('/', {'item': value}).json == {
        'valid': False, 'error': expected, 'translated': False,
    }


@pytest.mark.usefixtures('bottle_context')
def test_form_error_without_i18n():
    class InvalidForm(mod.Form):
        def validate(self):
            raise mod.ValidationError('unknown')

    app = bottle.Bottle()

    @app.post('/')
    def submit():
        form = InvalidForm(bottle.request.forms)
        return dict(valid=form.is_valid(), error=str(form.error))

    assert webtest.TestApp(app).post('/').json == {
        'valid': False, 'error': 'Form contains invalid data.',
    }


@pytest.mark.usefixtures('bottle_context')
def test_form_translation_per_request(monkeypatch):
    class InputForm(mod.Form):
        item = mod.StringField(validators=[mod.Required()])

    app = bottle.Bottle()
    app.config['catchall'] = False
    monkeypatch.setattr(bottle.BaseTemplate, 'defaults', {})
    french = gettext.NullTranslations()
    translate = mock.Mock(return_value='Champ obligatoire')
    french.gettext = translate
    with mock.patch('gettext.translation', side_effect=[gettext.NullTranslations(), french]):
        plugin = I18NPlugin(app, [('en', 'English'), ('fr', 'French')], 'en', 'unused')

    @app.post('/')
    def submit():
        form = InputForm(bottle.request.forms)
        assert not form.is_valid()
        return str(form.item.error)

    client = webtest.TestApp(plugin)
    translate.assert_not_called()
    assert client.post('/fr/').text == 'Champ obligatoire'
    translate.assert_called_with('This field is required')
    assert client.post('/en/').text == 'This field is required'
    translate.side_effect = AttributeError('translation failed')
    with pytest.raises(AttributeError, match='translation failed'):
        client.post('/fr/')


@pytest.mark.parametrize('checked', [False, True])
@pytest.mark.usefixtures('bottle_context')
def test_html_checkboxes(checked):
    class ConsentForm(mod.Form):
        consent = mod.BooleanField(validators=[mod.Required()])
        news = mod.BooleanField(default=True)
        terms = mod.BooleanField(value='terms_ok')

    app = bottle.Bottle()

    @app.get('/')
    def page():
        return """<form action="/" method="post">
            <input type="checkbox" name="consent">
            <input type="checkbox" name="news" checked>
            <input type="checkbox" name="terms" value="terms_ok">
        </form>"""

    @app.post('/')
    def submit():
        form = ConsentForm(bottle.request.forms)
        return dict(valid=form.is_valid(), data=form.processed_data,
                    error=str(form.consent.error), consent=form.consent.checked,
                    news=form.news.checked, terms=form.terms.checked)

    form = webtest.TestApp(app).get('/').form
    form['consent'].checked = checked
    form['news'].checked = False
    form['terms'].checked = True
    data = {'news': False, 'terms': True}
    if checked:
        data['consent'] = True
    assert form.submit().json == {
        'valid': checked, 'data': data, 'consent': checked,
        'error': '' if checked else 'This field is required',
        'news': False, 'terms': True,
    }


@pytest.mark.parametrize('expected, submitted, result', [
    (None, None, False),
    (None, 'on', True),
    (None, '', False),
    (None, 'other', False),
    (None, True, True),
    (None, False, False),
    (None, ['other', 'on'], True),
    (None, (None,), False),
    (None, [], False),
    (None, (), False),
    ('terms_ok', 'on', False),
    ('terms_ok', ('other', 'terms_ok'), True),
    (False, False, False),
    (0, False, False),
    (False, 0, True),
    (0, 0, True),
    ('', '', True),
])
def test_checkbox_binding(expected, submitted, result):
    field = mod.BooleanField(name='item', value=expected, default=not result)
    assert field.checked is not result
    field.bind_value(submitted)
    assert field.checked is result
    assert field.is_valid()
    assert field.processed_value is result


def test_field_revalidation_without_rebinding(bottle_context):
    limit = mod.InRangeValidator(max_value=2)
    field = mod.IntegerField(name='count', validators=[limit])
    field.bind_value('3')
    assert not field.is_valid()
    assert field.error == '3 is too large'
    limit.max_value = 3
    assert field.is_valid()
    assert field.error == ''
    assert field.processed_value == 3


@pytest.mark.parametrize('value', [None, '', 0, False])
def test_rebind_falsy_value(bottle_context, value):
    class InputForm(mod.Form):
        item = mod.FileField(validators=[mod.Required()])

    form = InputForm({'item': 'old'})
    assert form.is_valid()
    assert form.processed_data == {'item': 'old'}
    form.item.bind_value(value)
    assert form.item.value is value
    assert form.item.processed_value is value
    assert not form.is_valid()
    assert form.processed_data == {}
    assert form.item.error == 'This field is required'
    form.item.bind_value('new')
    assert form.item.error == ''
    assert form.is_valid()
    assert form.processed_data == {'item': 'new'}


def test_rebind_clears_field_error_immediately(bottle_context):
    field = mod.IntegerField(name='count')
    field.bind_value('bad')
    assert not field.is_valid()
    assert str(field.error) == 'Invalid value for this field'
    field.bind_value('4')
    assert str(field.error) == ''
    assert field.is_valid()
    assert field.processed_value == 4


@pytest.mark.parametrize('bad, message', [
    ('pre', 'Preprocessing failed'),
    ('bad', 'Invalid value for this field'),
    ('0', '0 is too small'),
    ('2', 'Postprocessing failed'),
])
def test_revalidate_field_stages(bottle_context, bad, message):
    class OrderForm(mod.Form):
        count = mod.IntegerField(validators=[mod.InRangeValidator(1)],
                                 messages={'pre': 'Preprocessing failed',
                                           'post': 'Postprocessing failed'})
        name = mod.StringField()

        def preprocess_count(self, value):
            if value == 'pre':
                raise mod.ValidationError('pre')
            return value

        def postprocess_count(self, value):
            if value == 2:
                raise mod.ValidationError('post')
            return value

    form = OrderForm({'count': bad, 'name': 'a'})
    for name in ('a', 'b'):
        form.name.bind_value(name)
        form.count.bind_value(bad)
        assert not form.is_valid()
        assert str(form.count.error) == message
        assert form.processed_data == {'name': name}
        form.count.bind_value('3')
        assert form.is_valid()
        assert form.count.error == ''
        assert form.processed_data == {'count': 3, 'name': name}


def test_revalidate_form_error_and_instance_isolation():
    class Pair(mod.Form):
        left = mod.IntegerField()
        right = mod.IntegerField()
        messages = {'equal': 'Choose different numbers'}

        def validate(self):
            if self.processed_data['left'] == self.processed_data['right']:
                raise mod.ValidationError('equal')

    first = Pair({'left': '1', 'right': '1'})
    second = Pair({'left': '2', 'right': '3'})
    assert not first.is_valid()
    assert first.error == 'Choose different numbers'
    assert first.processed_data == {'left': 1, 'right': 1}
    assert second.is_valid()
    first.right.bind_value('bad')
    assert not first.is_valid()
    assert first.error == ''
    assert first.processed_data == {'left': 1}
    first.right.bind_value('4')
    assert first.is_valid()
    assert first.error == first.right.error == ''
    assert first.processed_data == {'left': 1, 'right': 4}
    assert second.processed_data == {'left': 2, 'right': 3}
    assert second.error == second.right.error == ''


def test_repeat_validation_from_raw_input(bottle_context):
    events = []

    class CountForm(mod.Form):
        count = mod.IntegerField(validators=[mod.InRangeValidator(4, 4)])

        def preprocess_count(self, value):
            events.append(('pre', value, self.other.error))
            return str(int(value) + 1)

        def postprocess_count(self, value):
            events.append(('post', value))
            return value * 2

        other = mod.StringField(validators=[mod.Required()])

        def validate(self):
            events.append(('form', self.processed_data.copy()))

    form = CountForm({'count': '3', 'other': ''})
    results = form.processed_data
    assert not form.is_valid()
    assert form.other.error == 'This field is required'
    assert form.processed_data == {'count': 8}
    form.other.value = 'ok'
    expected = {'count': 8, 'other': 'ok'}
    for _ in range(2):
        events.clear()
        assert form.is_valid()
        assert events == [('pre', '3', ''), ('post', 4), ('form', expected)]
        assert form.count.value == '3'
        assert form.count.processed_value == 8
        assert form.processed_data is results
        assert form.processed_data == expected


# Existing date and range behavior.
@pytest.mark.parametrize('value', ['2024-02-29', 'February 29, 2024'])
def test_date_field_preserves_input(value):
    field = mod.DateField(name='day')
    field.bind_value(value)
    assert field.is_valid()
    assert type(field.processed_value) is str
    assert field.processed_value == value


@pytest.mark.parametrize('value', ['2023-02-29', 'not a date'])
def test_invalid_date(value):
    with pytest.raises(mod.ValidationError) as error:
        mod.DateValidator()(value)
    assert error.value.message == 'date'
    assert error.value.params['value'] == value
    assert error.value.params['exc']


@pytest.mark.parametrize('low, high, value', [
    (0, 5, 0), (0, 5, 5), (0, 5, 2.5), (0, 5, None),
    (0, None, float('inf')), (None, 5, float('-inf')),
    (None, None, float('nan')), (None, None, Decimal('NaN')),
    (Decimal('1'), Decimal('2'), Decimal('1.25')),
    ('a', 'z', 'm'),
])
def test_range_accepts(low, high, value):
    assert mod.InRangeValidator(low, high)(value) is None


@pytest.mark.parametrize('value, key, bound', [
    (-1, 'min_val', {'min': 0}),
    (5.1, 'max_val', {'max': 5}),
    (float('-inf'), 'min_val', {'min': 0}),
    (float('inf'), 'max_val', {'max': 5}),
])
def test_range_bound_errors(value, key, bound):
    with pytest.raises(mod.ValidationError) as error:
        mod.InRangeValidator(0, 5)(value)
    assert error.value.message == key
    assert error.value.params == {'value': value, **bound}


def test_float_field_without_bounds_accepts_nan():
    field = mod.FloatField(name='amount')
    field.bind_value('NaN')
    assert field.is_valid()
    assert str(field.processed_value) == 'nan'


# Regression cases for parser overflow and unordered numeric input.
def test_date_overflow_parameters():
    with mock.patch('dateutil.parser.parse', side_effect=OverflowError('too large')):
        with pytest.raises(mod.ValidationError) as error:
            mod.DateValidator()('9999999999999999')
    assert error.value.message == 'date'
    assert error.value.params == {'value': '9999999999999999', 'exc': 'too large'}


@pytest.mark.parametrize('low, high', [(0, None), (None, 5), (0, 5)])
@pytest.mark.parametrize('value', [float('nan'), Decimal('NaN'), Decimal('sNaN')])
def test_bounded_range_rejects_nan(low, high, value):
    with pytest.raises(mod.ValidationError) as error:
        mod.InRangeValidator(low, high)(value)
    assert error.value.message == 'nan'
    assert error.value.params['value'] is value


@pytest.mark.parametrize('field, value, expected', [
    (mod.DateField(), '9999999999999999',
     '9999999999999999 does not look like a valid date'),
    (mod.DateField(messages={'date': 'Invalid date: {value}'}),
     '9999999999999999', 'Invalid date: 9999999999999999'),
    (mod.FloatField(validators=[mod.InRangeValidator(0, 5)]),
     'NaN', 'nan is not a valid number'),
    (mod.FloatField(validators=[mod.InRangeValidator(max_value=5, messages={
        'nan': 'Invalid amount: {value}'})]), 'NaN', 'Invalid amount: nan'),
])
@pytest.mark.usefixtures('bottle_context')
def test_invalid_numeric_input_post(field, value, expected):
    class InputForm(mod.Form):
        item = field

    app = bottle.Bottle()

    @app.post('/')
    def submit():
        form = InputForm(bottle.request.forms)
        return dict(valid=form.is_valid(), error=str(form.item.error),
                    data=form.processed_data)

    result = webtest.TestApp(app).post('/', {'item': value}, status=200)
    assert result.json == {'valid': False, 'error': expected, 'data': {}}


@pytest.mark.parametrize('text, valid', [
    ('日本', True), ('한국', True), ('😀🚀', True), ('e\u0301', True),
    ('😀', False), ('日本語', False),
])
@pytest.mark.usefixtures('bottle_context')
def test_decoded_form_text(text, valid):
    class TextForm(mod.Form):
        title = mod.StringField(validators=[mod.LengthValidator(2, 2)])

    app = bottle.Bottle()

    @app.post('/')
    def submit():
        assert bottle.request.content_type.startswith('application/x-www-form-urlencoded')
        data = bottle.request.forms.decode()
        form = TextForm(data)
        return dict(valid=form.is_valid(), data=form.processed_data,
                    values=data.getall('title'))

    result = webtest.TestApp(app).post('/', [('title', 'first'), ('title', text)])
    assert result.json == {'valid': valid, 'data': {'title': text} if valid else {},
                           'values': ['first', text]}


@pytest.mark.parametrize('filename, content', [
    ('report.txt', b'abc\x00\xff'), ('empty.txt', b''), ('', b''), (None, None),
])
@pytest.mark.usefixtures('bottle_context')
def test_multipart_form(filename, content):
    class UploadForm(mod.Form):
        title = mod.StringField(validators=[mod.LengthValidator(5, 5)])
        attachment = mod.FileField(validators=[mod.Required()])

    app = bottle.Bottle()

    @app.post('/')
    def submit():
        req = bottle.request
        assert req.content_type.startswith('multipart/form-data')
        assert 'title' not in req.files
        assert req.forms.decode()['title'] == '日本한국😀'
        form = UploadForm(req.POST)
        valid = form.is_valid()
        assert form.processed_data['title'] == '日本한국😀'
        if filename:
            upload = form.processed_data['attachment']
            assert upload is req.files['attachment']
            assert 'attachment' not in req.forms
            assert upload.raw_filename == upload.filename == filename
            assert upload.file.read() == content
        else:
            assert 'attachment' not in req.files
            assert req.forms.get('attachment') == filename
            assert form.attachment.value == filename
            assert form.attachment.error == 'This field is required'
        return dict(valid=valid)

    files = [('attachment', filename, content)] if filename is not None else None
    result = webtest.TestApp(app).post('/', {'title': '日本한국😀'},
                                        content_type='multipart/form-data',
                                        upload_files=files)
    assert result.json == {'valid': bool(filename)}


@pytest.mark.parametrize('field', [mod.IntegerField, mod.FloatField])
def test_optional_number_missing_and_blank(field):
    class NumberForm(mod.Form):
        amount = field()

    missing = NumberForm({})
    assert missing.is_valid()
    assert missing.processed_data == {'amount': None}
    blank = NumberForm({'amount': ''})
    assert blank.is_valid()
    assert blank.amount.value == ''
    assert blank.amount.processed_value is None
    assert blank.processed_data == {'amount': None}


class NumericText(str):
    pass


@pytest.mark.parametrize('field, number', [(mod.IntegerField, int), (mod.FloatField, float)])
@pytest.mark.parametrize('data, expected, error', [
    ({}, None, 'required'),
    ({'x': None}, None, 'required'),
    ({'x': ''}, None, 'required'),
    ({'x': NumericText('')}, None, 'required'),
    ({'x': ' '}, ' ', 'generic'),
    ({'x': '\t'}, '\t', 'generic'),
    ({'x': '\n'}, '\n', 'generic'),
    ({'x': '\u3000'}, '\u3000', 'generic'),
    ({'x': 'abc'}, 'abc', 'generic'),
    ({'x': b''}, b'', 'generic'),
    ({'x': b'12'}, 12, None),
    ({'x': 0}, 0, 'required'),
    ({'x': '0'}, 0, 'required'),
    ({'x': False}, 0, 'required'),
    ({'x': True}, 1, None),
    ({'x': 42}, 42, None),
    ({'x': NumericText(' -3 ')}, -3, None),
])
def test_number_boundaries(field, number, data, expected, error):
    class OptionalNumber(mod.Form):
        x = field()

    class RequiredNumber(mod.Form):
        x = field(validators=[mod.Required()])

    if type(expected) is int:
        expected = number(expected)
    optional_error = 'generic' if error == 'generic' else None
    for form, key in [(OptionalNumber(data), optional_error), (RequiredNumber(data), error)]:
        assert form.is_valid() is (key is None)
        assert form.x.value is data.get('x')
        assert type(form.x.processed_value) is type(expected)
        assert form.x.processed_value == expected
        assert (form.x._error.message if form.x._error else None) == key
        assert str(form.x.error) == {
            None: '', 'generic': 'Invalid value for this field',
            'required': 'This field is required',
        }[key]
        assert form.processed_data == ({} if key else {'x': expected})


@pytest.mark.parametrize('raw, expected', [
    ('-1.5', -1.5), ('Infinity', float('inf')), ('-Infinity', float('-inf')),
    ('NaN', float('nan')),
])
def test_float_required_nonzero(raw, expected):
    class Numbers(mod.Form):
        optional = mod.FloatField()
        required = mod.FloatField(validators=[mod.Required()])

    form = Numbers({'optional': raw, 'required': raw})
    assert form.is_valid()
    assert set(form.processed_data) == {'optional', 'required'}
    for name, field in form.fields.items():
        assert field.value == raw
        assert field.error == ''
        assert type(field.processed_value) is float
        assert field.processed_value is form.processed_data[name]
        if math.isnan(expected):
            assert math.isnan(field.processed_value)
        else:
            assert field.processed_value == expected


@pytest.mark.parametrize('field', [mod.IntegerField, mod.FloatField])
def test_blank_number_pipeline(field):
    events = []

    class Record(mod.Validator):
        def validate(self, value):
            events.append(('validator', value))

    class Order(mod.Form):
        amount = field(validators=[mod.InRangeValidator(1, 100), Record()])

        def preprocess_amount(self, value):
            events.append(('pre', value))
            return value

        def postprocess_amount(self, value):
            events.append(('post', value))
            return value

        def validate(self):
            events.append(('form', self.processed_data['amount']))

    form = Order({'amount': ''})
    assert form.is_valid()
    assert events == [('pre', ''), ('validator', None), ('post', None), ('form', None)]
    assert form.processed_data == {'amount': None}


@pytest.mark.usefixtures('bottle_context')
@pytest.mark.parametrize('encoding', ['application/x-www-form-urlencoded', 'multipart/form-data'])
@pytest.mark.parametrize('field', [mod.IntegerField, mod.FloatField])
def test_number_submission(field, encoding):
    class Numbers(mod.Form):
        optional = field()
        required = field(validators=[mod.Required()],
                         messages={'generic': 'Invalid', 'required': 'Missing'})
        invalid = field(messages={'generic': 'Invalid'})
        zero = field()
        valid = field(validators=[mod.Required()])

    app = bottle.Bottle()

    @app.get('/')
    def show():
        return f"""
        <form method="post" enctype="{encoding}">
          <input type="number" name="optional">
          <input type="number" name="required">
          <input type="text" name="invalid" value="abc">
          <input type="number" name="zero" value="0">
          <input type="number" name="valid" value="-12">
        </form>
        """

    @app.post('/')
    def submit():
        assert bottle.request.content_type.startswith(encoding)
        form = Numbers(bottle.request.forms)
        assert not form.is_valid()
        assert form.optional.value == form.required.value == ''
        assert form.invalid.value == form.invalid.processed_value == 'abc'
        return dict(data=form.processed_data, errors={
            name: str(item.error) for name, item in form.fields.items() if item.error
        })

    result = webtest.TestApp(app).get('/').form.submit(status=200)
    assert result.json == {
        'data': {'optional': None, 'zero': 0, 'valid': -12},
        'errors': {'required': 'Missing', 'invalid': 'Invalid'},
    }


@pytest.mark.parametrize('field, number', [(mod.IntegerField, int), (mod.FloatField, float)])
@pytest.mark.parametrize('required', [False, True])
def test_number_revalidation(field, number, required):
    class Order(mod.Form):
        amount = field(validators=[mod.Required()] if required else [])
        name = mod.StringField()

    form = Order({'name': 'Ada'})
    results = form.processed_data
    blank_error = 'This field is required' if required else ''
    for raw, parsed, error in [
        ('', None, blank_error),
        ('2', number(2), ''),
        ('', None, blank_error),
        ('bad', 'bad', 'Invalid value for this field'),
        ('3', number(3), ''),
        ('bad', 'bad', 'Invalid value for this field'),
        ('', None, blank_error),
        ('4', number(4), ''),
    ]:
        form.amount.bind_value(raw)
        assert form.amount.error == ''
        expected = {'name': 'Ada'}
        if not error:
            expected['amount'] = parsed
        for _ in range(2):
            assert form.is_valid() is (not error)
            assert form.amount.value == raw
            assert type(form.amount.processed_value) is type(parsed)
            assert form.amount.processed_value == parsed
            assert str(form.amount.error) == error
            assert form.error == ''
            assert form.processed_data is results
            assert results == expected


@pytest.mark.parametrize('field', [mod.IntegerField, mod.FloatField])
def test_number_processor_recovery(field):
    events = []

    class Order(mod.Form):
        amount = field(messages={'pre': 'Bad input', 'post': 'Bad result'})

        def preprocess_amount(self, value):
            events.append(('pre', value))
            if value == 'reject':
                raise mod.ValidationError('pre')
            if value == 'skip':
                return None
            return '2' if value == '' else value

        def postprocess_amount(self, value):
            events.append(('post', value))
            if value == -1:
                raise mod.ValidationError('post')
            return 0 if value is None else value + 1

        def validate(self):
            events.append(('form', self.processed_data['amount']))

    form = Order({})
    for raw, error, expected, stages in [
        ('reject', 'Bad input', {}, []),
        ('', '', {'amount': 3}, [('post', 2), ('form', 3)]),
        ('-1', 'Bad result', {}, [('post', -1)]),
        ('skip', '', {'amount': 0}, [('post', None), ('form', 0)]),
    ]:
        form.amount.bind_value(raw)
        for _ in range(2):
            events.clear()
            assert form.is_valid() is (not error)
            assert events == [('pre', raw)] + stages
            assert form.amount.value == raw
            assert form.amount.error == error
            assert form.processed_data == expected


@pytest.mark.parametrize('stage', ['validator', 'postprocessor'])
def test_blank_number_custom_type_error(stage):
    callback = mock.Mock(messages={}, side_effect=lambda value: value + 1)

    class Order(mod.Form):
        amount = mod.IntegerField(validators=[callback] if stage == 'validator' else [])

        def postprocess_amount(self, value):
            return callback(value) if stage == 'postprocessor' else value

    form = Order({'amount': ''})
    with pytest.raises(TypeError):
        form.is_valid()
    callback.assert_called_once_with(None)
    form.amount.bind_value('2')
    assert form.is_valid()
    assert form.processed_data == {'amount': 2 if stage == 'validator' else 3}


@pytest.mark.usefixtures('bottle_context')
def test_required_repeated_number_submission():
    class Order(mod.Form):
        accepted = mod.BooleanField(default=True, validators=[mod.Required()])
        amount = mod.IntegerField()
        quantity = mod.FloatField(validators=[mod.Required()])
        tags = mod.MultiValueField(validators=[mod.Required()])

    app = bottle.Bottle()

    @app.post('/')
    def submit():
        form = Order(bottle.request.forms)
        assert not form.accepted.checked
        assert not form.is_valid()
        return dict(data=form.processed_data, errors={
            name: str(item.error) for name, item in form.fields.items() if item.error
        })

    response = webtest.TestApp(app).post('/', [
        ('amount', '5'), ('amount', ''), ('quantity', '1'), ('quantity', ''),
        ('tags', '0'), ('tags', ''),
    ])
    assert response.json == {
        'data': {'amount': None, 'tags': ['0', '']},
        'errors': {'accepted': 'This field is required', 'quantity': 'This field is required'},
    }


def test_required_after_parsing():
    class InputForm(mod.Form):
        text = mod.StringField(validators=[mod.Required()])
        number = mod.IntegerField(validators=[mod.Required()])
        flag = mod.BooleanField(validators=[mod.Required()])

    form = InputForm({'text': '0', 'number': '0', 'flag': False})
    assert not form.is_valid()
    assert form.processed_data == {'text': '0'}


@pytest.mark.usefixtures('bottle_context')
def test_csrf_form_submission():
    class InputForm(mod.Form):
        name = mod.StringField(validators=[mod.Required()])

    app = bottle.Bottle()
    app.config['csrf.secret'] = 'test-only'
    submissions = []

    @app.get('/')
    @csrf_token
    def page():
        return form_tag(method='POST', action='/', csrf=True) + '<input name="name"></form>'

    @app.post('/')
    @csrf_protect
    def submit():
        form = InputForm(bottle.request.forms.decode())
        submissions.append(form)
        return dict(valid=form.is_valid(), data=form.processed_data)

    client = webtest.TestApp(app)
    page_form = client.get('/').form
    assert page_form['_csrf_token'].value
    page_form['name'] = '日本'
    assert page_form.submit().json == {'valid': True, 'data': {'name': '日本'}}
    page_form = client.get('/').form
    page_form['_csrf_token'] = 'invalid'
    page_form.submit(status=403)
    assert len(submissions) == 1


@pytest.mark.parametrize('value', [None, '', 'abc', '東京駅', 'café'])
def test_regex_optional_unicode(value):
    assert mod.RegexValidator(r'\w+')(value) is None


@pytest.mark.parametrize('value', ['xyz', 'abc!', '!abc', 'abc\n', ' ', 'ABC'])
def test_regex_requires_full_match(value):
    with pytest.raises(mod.ValidationError) as error:
        mod.RegexValidator('abc')(value)
    assert error.value.message == 'regex'


def test_regex_flags():
    mod.RegexValidator('abc', flags=re.IGNORECASE)('ABC')


def test_regex_compiled_pattern():
    pattern = re.compile('abc', re.IGNORECASE)
    validator = mod.RegexValidator(pattern)
    validator('ABC')
    with pytest.raises(ValueError):
        mod.RegexValidator(pattern, flags=re.ASCII)


def test_regex_invalid_pattern_at_construction():
    with pytest.raises(re.error):
        mod.RegexValidator('[')


@pytest.mark.parametrize('value, expected', [
    (None, 'This field is required'),
    ('', 'This field is required'),
    ('  ', 'This field is required'),
    ('abc!', 'Unknown code abc!'),
    ('abc', None),
])
def test_regex_form(value, expected):
    class CodeForm(mod.Form):
        code = mod.StringField(validators=[
            mod.Required(),
            mod.RegexValidator('[a-z]+', messages={'regex': 'Unknown code {value}'}),
        ])

    form = CodeForm({'code': value})
    assert form.is_valid() is (expected is None)
    if expected:
        assert str(form.code.error) == expected


@pytest.mark.usefixtures('bottle_context')
def test_regex_lazy_translation():
    class CodeForm(mod.Form):
        code = mod.StringField(validators=[mod.RegexValidator('[0-9]+')])

    form = CodeForm({'code': 'abc'})
    assert not form.is_valid()
    translator = mock.Mock()
    translator.gettext.return_value = 'Format invalide'
    bottle.request.gettext = translator
    assert str(form.code.error) == 'Format invalide'
    translator.gettext.assert_called_with('Invalid format')


class TestValidatorLists:

    @pytest.mark.parametrize('field_type, empty', [
        (mod.StringField, ''), (mod.MultiValueField, []),
    ])
    def test_clear(self, field_type, empty):
        source = [mod.Required()]

        class Example(mod.Form):
            item = field_type(validators=source)

        a, b = Example({}), Example({})
        assert not a.is_valid()
        assert not b.is_valid()
        a.item.validators.clear()
        assert a.is_valid()
        assert a.processed_data == {'item': empty}
        assert a.item.error == ''
        c = Example({})
        assert [b.is_valid(), c.is_valid()] == [False, False]
        for form in (b, c):
            assert form.processed_data == {}
            assert form.item.error == 'This field is required'
            form.item.bind_value('ok')
            assert form.is_valid()
            assert form.processed_data == {'item': form.item.value}
            assert form.item.error == ''
        assert len(source) == 1

    @pytest.mark.parametrize('target', ['parent', 'child', 'other'])
    def test_remove(self, target):
        required = mod.Required()
        source = [required]

        class Parent(mod.Form):
            item = mod.StringField(validators=source)

        class Child(Parent):
            pass

        class Other(mod.Form):
            item = mod.StringField(validators=source)

        forms = dict(parent=Parent({}), child=Child({}), other=Other({}))
        forms[target].item.validators.remove(required)
        for key, form in forms.items():
            assert form.is_valid() == (key == target)
            assert form.processed_data == ({'item': ''} if key == target else {})
            assert form.item.error == ('' if key == target else 'This field is required')
        assert source == [required]

    @pytest.mark.parametrize('source_type', [list, tuple])
    def test_append(self, source_type):
        validator = mod.LengthValidator(max_len=3)
        source = source_type([validator])

        class Pair(mod.Form):
            first = mod.StringField(validators=source)
            second = mod.StringField(validators=source)

        form = Pair({})
        assert isinstance(form.first.validators, list)
        assert form.first.validators[0] is form.second.validators[0] is validator
        form.first.validators.append(mod.Required())
        assert not form.is_valid()
        assert str(form.first.error) == str(form.first.generic_error)
        assert str(form.second.error) == ''
        assert form.processed_data == {'second': ''}
        assert list(source) == [validator]

    @pytest.mark.parametrize('source', [None, []])
    def test_empty(self, source):
        a, b = [mod.StringField(name=name, validators=source) for name in 'ab']
        assert a.validators is not b.validators
        assert a.validators is not source
        a.validators.append(mod.Required())
        assert not a.is_valid()
        assert b.is_valid()

    @pytest.mark.parametrize('messages, expected', [
        ({}, 'last'), ({'required': 'field'}, 'field'),
    ])
    def test_custom_order_and_messages(self, messages, expected):
        calls = []

        class Record(mod.Validator):
            def validate(self, data):
                calls.append((self, data))

        class Item(mod.StringField):
            messages = {'required': 'default'}

        first = Record()
        last = Record(messages={'required': 'last'})
        source = [first, mod.Required(), last]
        a, b = [Item(name=name, validators=source, messages=messages)
                for name in 'ab']
        source.clear()
        assert not a.is_valid()
        assert a.error == expected
        assert calls == [(first, '')]
        b.bind_value('ok')
        assert b.is_valid()
        assert calls == [(first, ''), (first, 'ok'), (last, 'ok')]

    def test_date(self):
        required = mod.Required()
        source = [required]

        class Example(mod.Form):
            day = mod.DateField(validators=source)

        for value, valid in [('invalid', False), ('2026-01-01', True)]:
            form = Example({'day': value})
            date, extra = form.day.validators
            assert isinstance(date, mod.DateValidator)
            assert extra is required
            assert form.is_valid() is valid
        assert source == [required]


class TestSelectChoices:

    @pytest.mark.parametrize('operation', ['append', 'remove', 'clear', 'replace'])
    def test_mutation(self, operation):
        original = [(1, '一'), ('b', '二')]
        source = original.copy()

        class Example(mod.Form):
            item = mod.SelectField(choices=source, validators=[mod.Required()])

        adding = operation == 'append'
        data = {'item': 'new' if adding else '1'}
        a, b = Example(data), Example(data)
        assert b.is_valid() is not adding
        choices = a.item.choices
        if adding:
            choices.append(('new', '追加'))
        elif operation == 'remove':
            choices.remove(original[0])
        elif operation == 'clear':
            choices.clear()
        else:
            choices[0] = ('new', '変更')

        c = Example(data)
        results = [form.is_valid() for form in (a, b, c)]
        assert results == [adding, not adding, not adding]
        assert source == original
        for form in (b, c):
            assert form.item.choices == original
            assert form.processed_data == ({} if adding else {'item': '1'})
            error = 'Invalid value for this field' if adding else ''
            assert str(form.item.error) == error
            form.item.bind_value('b')
            assert form.is_valid()
            assert form.processed_data == {'item': 'b'}
            assert form.item.error == ''

    @pytest.mark.parametrize('change_child', [False, True])
    def test_shared_declarations(self, change_child):
        source = [('a', 'A')]

        class Parent(mod.Form):
            first = mod.SelectField(choices=source)
            second = mod.SelectField(choices=source)

        class Child(Parent):
            pass

        class Other(mod.Form):
            first = mod.SelectField(choices=source)

        data = {'first': 'a', 'second': 'a'}
        parent, child = Parent(data), Child(data)
        changed, unchanged = (child, parent) if change_child else (parent, child)
        changed.first.choices.clear()
        assert not changed.is_valid()
        assert changed.processed_data == {'second': 'a'}
        assert unchanged.is_valid()
        assert unchanged.processed_data == data
        assert Other(data).is_valid()

    def test_lazy_label(self, bottle_context):
        from bottle_utils.i18n import lazy_gettext

        label = lazy_gettext('One')
        pair = (1, label)
        source = [pair]

        class Example(mod.Form):
            item = mod.SelectField(choices=source)

        form = Example({'item': 1})
        source.clear()
        assert form.is_valid()
        assert form.processed_data == {'item': '1'}
        assert form.item.choices[0] is pair
        assert form.item.choices[0][1] is label
        assert not Example({'item': 1}).is_valid()

    @pytest.mark.parametrize('source', [None, [], ()])
    def test_empty(self, source):
        field = mod.SelectField(name='item', choices=source)
        assert field.choices == ()
        assert not field.is_valid()
