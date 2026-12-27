# -*- coding: utf-8 -*-

"""
test_html.py: Unit tests for ``bottle_utils.html`` module

Bottle Utils
2014 Outernet Inc <hello@outernet.is>
All rights reserved

Licensed under BSD license. See ``LICENSE`` file in the source directory.
"""

import pytest

import urllib.parse as urlparse

import bottle
import webtest

import bottle_utils.common as common
import bottle_utils.html as mod
from bottle_utils.meta import Metadata


def assert_attr(s, name, val):
    assert ('%s="%s"' % (name, val)) in s


def assert_value(s, val):
    assert_attr(s, 'value', val)


def assert_type(s, val):
    assert_attr(s, 'type', val)


def assert_name(s, val):
    assert_attr(s, 'name', val)


def assert_tag(s, name):
    assert s.startswith('<' + name) and s.endswith('>')


def assert_content(s, content):
    assert ('>%s<' % content) in s


def test_plur():
    assert mod.plur('book', 1) == 'book'
    assert mod.plur('book', 2) == 'books'


def test_custom_plural_function():
    pfunc = lambda n: n > 2
    assert mod.plur('book', 1, pfunc) == 'book'
    assert mod.plur('book', 2, pfunc) == 'book'
    assert mod.plur('book', 3, pfunc) == 'books'


def test_custom_convert_function():
    cfunc = lambda s, p: s + 'mi' if p else s
    assert mod.plur('book', 1, convert=cfunc) == 'book'
    assert mod.plur('book', 2, convert=cfunc) == 'bookmi'


def test_hsize():
    assert mod.hsize(12) == '12.00 B'
    assert mod.hsize(1030) == '1.01 KB'
    assert mod.hsize(2097152) == '2.00 MB'
    assert mod.hsize(12, sep='') == '12.00B'
    assert mod.hsize(12, rounding=0) == '12 B'


def test_hsize_step():
    assert mod.hsize(12, step=1000) == '12.00 B'
    assert mod.hsize(1200, step=1000) == '1.20 KB'


def test_hsize_units():
    assert mod.hsize(12, 'm', 1000) == '12.00 m'
    assert mod.hsize(1200, 'm', 1000) == '1.20 Km'


def test_attr():
    assert mod.attr('foo', 'bar') == 'foo="bar"'
    assert mod.attr('foo', 1) == 'foo="1"'


def test_tag():
    assert mod.tag('foo') == '<foo></foo>'


def test_tag_content():
    assert mod.tag('foo', 'bar') == '<foo>bar</foo>'


def test_tag_content_html():
    assert mod.tag('foo', '<bar>') == '<foo><bar></foo>'


def test_nonclosing_tag():
    assert mod.tag('foo', nonclosing=True) == '<foo>'
    assert mod.tag('foo', 'bar', nonclosing=True) == '<foo>'


def test_tag_attributes():
    assert mod.tag('foo', bar='fam') == '<foo bar="fam"></foo>'


def test_tag_attribute_with_underscore():
    assert mod.tag('foo', _bar='fam') == '<foo bar="fam"></foo>'


def test_hidden_field():
    s = mod.HIDDEN('foo', 'bar')
    # Making partial assumptions because attribute order is not always same
    assert_tag(s, 'input')
    assert_type(s, 'hidden')
    assert_name(s, 'foo')
    assert_value(s, 'bar')


def test_vinput():
    s = mod.vinput('foo', {})
    assert_tag(s, 'input')
    assert_name(s, 'foo')
    assert_attr(s, 'id', 'foo')


def test_vinput_override_id():
    s = mod.vinput('foo', {}, _id='bar')
    assert_attr(s, 'id', 'bar')


def test_vinput_value():
    s = mod.vinput('foo', {'foo': '12'})
    assert_value(s, '12')


def test_varea():
    s = mod.varea('foo', {})
    assert_tag(s, 'textarea')
    assert_name(s, 'foo')
    assert_attr(s, 'id', 'foo')


def test_varea_override_id():
    s = mod.varea('foo', {}, _id='bar')
    assert_attr(s, 'id', 'bar')


def test_varea_value():
    s = mod.varea('foo', {'foo': 'bar'})
    assert_content(s, 'bar')


def test_vcheckbox():
    s = mod.vcheckbox('foo', 'fooval', {})
    assert_tag(s, 'input')
    assert_type(s, 'checkbox')
    assert_value(s, 'fooval')
    assert_attr(s, 'id', 'foo')


def test_vcheckbox_value():
    s = mod.vcheckbox('foo', 'fooval', {'foo': 'fooval'})
    assert 'checked' in s


def test_vcheckbox_value_with_string_coertion():
    s = mod.vcheckbox('foo', 1, {'foo': '1'})
    assert 'checked' in s


def test_vcheckbox_value_no_partial_match():
    s = mod.vcheckbox('foo', 'fooval', {'foo': 'foovaliant'})
    assert 'checked' not in s


def test_vcheckbox_values_list():
    s = mod.vcheckbox('foo', 'fooval', {'foo': ['fooval', 'barval']})
    assert 'checked' in s


def test_vcheckbox_default():
    s = mod.vcheckbox('foo', 'fooval', {}, True)
    assert 'checked' in s
    s = mod.vcheckbox('foo', 'fooval', {}, False)
    assert 'checked' not in s


def test_vselect():
    s = mod.vselect('foo', [], {})
    assert_tag(s, 'select')
    assert_content(s, '')


def test_vselect_choices():
    s = mod.vselect('foo', ((1, 'bar'), (2, 'baz')), {})
    assert mod.tag('option', 'bar', value=1) in s
    assert mod.tag('option', 'baz', value=2) in s


def test_vselect_value():
    # FIXME: This test may fail in Python 3.4 because of HTML attribute
    # ordering.
    s = mod.vselect('foo', ((1, 'bar'), (2, 'baz')), {'foo': 1})
    assert mod.tag('option', 'bar', value=1, selected=None) in s
    assert mod.tag('option', 'baz', value=2) in s
    s = mod.vselect('foo', ((1, 'bar'), (2, 'baz')), {'foo': 2})
    assert mod.tag('option', 'bar', value=1) in s
    assert mod.tag('option', 'baz', value=2, selected=None) in s


def test_vselect_value_with_unicode_coertion():
    # FIXME: This test may fail in Python 3.4 because of HTML attribute
    # ordering.
    s = mod.vselect('foo', ((1, 'bar'), (2, 'baz')), {'foo': '1'})
    assert mod.tag('option', 'bar', value=1, selected=None) in s
    assert mod.tag('option', 'baz', value=2) in s
    s = mod.vselect('foo', ((1, 'bar'), (2, 'baz')), {'foo': 2})
    assert mod.tag('option', 'bar', value=1) in s
    assert mod.tag('option', 'baz', value=2, selected=None) in s


def test_vselect_empty():
    s = mod.vselect('foo', ((1, 'bar'),), {}, empty='foo')
    assert mod.tag('option', 'foo', value=None) in s
    assert mod.tag('option', 'bar', value=1) in s


def test_form_tag_default():
    assert mod.form() == '<form>'


def test_form_tag_method():
    assert mod.form('POST') == '<form method="POST">'
    assert mod.form('GET') == '<form method="GET">'


def test_form_tag_faux_method():
    assert '<form method="POST">' in mod.form('PUT')
    assert mod.HIDDEN('_method', 'PUT') in mod.form('PUT')


def test_form_action():
    assert mod.form(action='/foo') == '<form action="/foo">'


def test_form_multipart():
    assert mod.form(multipart=True) == '<form enctype="multipart/form-data">'


def test_form_other_attrs():
    assert mod.form(_id='foo') == '<form id="foo">'


def test_link_other():
    s = mod.link_other('foo', '/bar', '/baz')
    assert_tag(s, 'a')
    assert_attr(s, 'href', '/bar')
    s = mod.link_other('foo', '/bar', '/bar')
    assert s == '<span>foo</span>'


def test_link_other_alternative_wrapper():
    s = mod.link_other('foo', '/bar', '/bar', mod.SPAN)
    assert_tag(s, 'span')
    assert_content(s, 'foo')


def test_link_other_common_kwargs():
    s = mod.link_other('foo', '/bar', '/baz', mod.SPAN, _class='cls')
    assert_attr(s, 'class', 'cls')
    s = mod.link_other('foo', '/bar', '/bar', mod.SPAN, _class='cls')
    assert_attr(s, 'class', 'cls')


def test_trunc():
    assert mod.trunc('123456789', 10) == '123456789'
    assert mod.trunc('123456789', 4) == '1234...'


def test_yesno():
    assert mod.yesno(True) == 'yes'
    assert mod.yesno(False) == 'no'


def test_yesno_custom_yes_no():
    assert mod.yesno(True, 'available', 'not available') == 'available'
    assert mod.yesno(False, 'available', 'not available') == 'not available'


def test_query_cls_is_form_dict():
    qs = 'a=1&b=2'
    q = mod.QueryDict(qs)
    assert q['a'] == '1'
    assert q['b'] == '2'


def test_query_to_string():
    qs = 'a=1&b=2'
    q = mod.QueryDict(qs)
    # NOTE: order of keys is non-deterministic
    assert str(q) in ['a=1&b=2', 'b=2&a=1']


def test_query_empty():
    q = mod.QueryDict()
    assert str(q) == ''


@pytest.mark.parametrize(('qs', 'pairs', 'encoded'), [
    ('', [], ''),
    ('&&', [], ''),
    ('a=', [('a', '')], 'a='),
    ('a', [('a', '')], 'a='),
    ('=value', [('', 'value')], '=value'),
    ('=', [('', '')], '='),
    ('a=1&&b=2&', [('a', '1'), ('b', '2')], 'a=1&b=2'),
    ('x=a=b', [('x', 'a=b')], 'x=a%3Db'),
    ('a=1;b=2', [('a', '1;b=2')], 'a=1%3Bb%3D2'),
    ('a=1|b=2', [('a', '1|b=2')], 'a=1%7Cb%3D2'),
    ('?a=1', [('?a', '1')], '%3Fa=1'),
    ('x=1#y', [('x', '1#y')], 'x=1%23y'),
    ('a+b=c+d%2B', [('a b', 'c d+')], 'a%20b=c%20d%2B'),
    ('x=%26%3D%3B%2F', [('x', '&=;/')], 'x=%26%3D%3B/'),
    ('x=%2520', [('x', '%20')], 'x=%2520'),
    ('x=%', [('x', '%')], 'x=%25'),
    ('x=%2', [('x', '%2')], 'x=%252'),
    ('x=%GG', [('x', '%GG')], 'x=%25GG'),
    ('x=%00', [('x', '\x00')], 'x=%00'),
    ('日=本', [('日', '本')], '%E6%97%A5=%E6%9C%AC'),
    ('q=%E6%97%A5', [('q', '日')], 'q=%E6%97%A5'),
    ('%C3%A9=x', [('é', 'x')], '%C3%A9=x'),
    ('q=caf%E9', [('q', 'café')], 'q=caf%C3%A9'),
    ('q=%E6%97%A5%FF%C3%A9', [('q', '日ÿé')], 'q=%E6%97%A5%C3%BF%C3%A9'),
    ('%FF=1&%FE=2', [('ÿ', '1'), ('þ', '2')], '%C3%BF=1&%C3%BE=2'),
    ('q=%FF', [('q', '\xff')], 'q=%C3%BF'),
    ('q=%C3%28', [('q', '\xc3(')], 'q=%C3%83%28'),
])
def test_query_parsing_and_serialization(qs, pairs, encoded):
    query = mod.QueryDict(qs)
    assert list(query.allitems()) == pairs
    assert str(query) == encoded
    assert query.to_qs() == '?' + encoded
    assert list(mod.QueryDict(encoded).allitems()) == pairs


@pytest.mark.parametrize('text', ['日本語', '한국어', '中文', 'café', '🍣'])
def test_query_utf8_round_trip(text):
    encoded = urlparse.urlencode([(text, text)])
    query = mod.QueryDict(encoded)
    assert query[text] == text
    assert str(query) == encoded
    assert str(mod.QueryDict(text + '=' + text)) == encoded


def test_query_equivalent_keys():
    qs = 'é=1&%C3%A9=&%E9=3&%c3%a9'
    query = mod.QueryDict(qs)
    assert list(query) == ['é']
    assert query.getall('é') == ['1', '', '3', '']
    assert str(query) == '%C3%A9=1&%C3%A9=&%C3%A9=3&%C3%A9='
    assert str(mod.set_qparam(qs, é='日')) == '%C3%A9=%E6%97%A5'
    assert str(mod.del_qparam(qs, 'é')) == ''


@pytest.mark.usefixtures('bottle_context')
def test_query_from_bottle_request():
    app = bottle.Bottle()

    @app.get('/')
    def index():
        query = mod.add_qparam(q='🍣')
        return dict(raw=bottle.request.query_string,
                    decoded=bottle.request.query.getunicode('q'),
                    values=query.getall('q'), encoded=str(query))

    qs = 'q=&q=%E6%97%A5'
    result = webtest.TestApp(app).get('/?' + qs).json
    assert result == dict(raw=qs, decoded='日', values=['', '日', '🍣'],
                          encoded=qs + '&q=%F0%9F%8D%A3')


@pytest.mark.parametrize(('qs', 'values'), [
    ('a=1&a=2', ['1', '2']),
    ('a=1&a=', ['1', '']),
    ('a=1&%61=3', ['1', '3']),
    ('a=&a=1&a&a=1', ['', '1', '', '1']),
])
def test_query_duplicate_keys(qs, values):
    query = mod.QueryDict(qs)
    assert query['a'] == values[-1]
    assert query.getall('a') == values
    assert list(query.allitems()) == [('a', value) for value in values]
    assert mod.add_qparam(query, a='4').getall('a') == values + ['4']


def test_query_interleaved_keys():
    query = mod.QueryDict('b=2&a=&b=1&a=3&b=')
    assert list(query) == ['b', 'a']
    assert query.getall('b') == ['2', '1', '']
    assert query.getall('a') == ['', '3']
    assert list(query.allitems()) == [
        ('b', '2'), ('b', '1'), ('b', ''), ('a', ''), ('a', '3'),
    ]
    assert str(query) == 'b=2&b=1&b=&a=&a=3'
    assert query.to_qs() == '?b=2&b=1&b=&a=&a=3'


def test_query_helpers_with_duplicate_keys():
    qs = 'a=1&b=2&a=&b=3'
    assert str(mod.add_qparam(qs, a=4)) == 'a=1&a=&a=4&b=2&b=3'
    assert str(mod.set_qparam(qs, a=4)) == 'a=4&b=2&b=3'
    assert str(mod.del_qparam(qs, 'a')) == 'b=2&b=3'


@pytest.mark.parametrize(('qs', 'error'), [
    (None, AttributeError),
    (0, AttributeError),
    (False, AttributeError),
    ([], AttributeError),
    (b'', TypeError),
    (b'a=1', TypeError),
    (bytearray(b'a=1'), TypeError),
])
def test_query_invalid_input_type(qs, error):
    with pytest.raises(error):
        mod.QueryDict(qs)


@pytest.mark.parametrize('qs', [None, ''])
def test_query_helpers_fall_back_to_request(bottle_context, qs):
    bottle_context.environ['QUERY_STRING'] = 'a=1&b='
    assert str(mod.add_qparam(qs, a=2)) == 'a=1&a=2&b='
    assert str(mod.set_qparam(qs, a=2)) == 'a=2&b='
    assert str(mod.del_qparam(qs, 'a')) == 'b='


def test_query_with_unicode():
    q = mod.QueryDict()
    q['a'] = 'јуникод'
    assert str(q) == 'a=%D1%98%D1%83%D0%BD%D0%B8%D0%BA%D0%BE%D0%B4'


def test_query_add():
    q = mod.QueryDict()
    q.add_qparam(a=1)
    assert str(q) == 'a=1'


def test_query_add_multiple():
    q = mod.QueryDict()
    q.add_qparam(a=1, b=2)
    assert str(q) in ['a=1&b=2', 'b=2&a=1']


def test_query_add_chaining():
    q = mod.QueryDict()
    q.add_qparam(a=1).add_qparam(b=2)
    assert str(q) in ['a=1&b=2', 'b=2&a=1']


def test_query_set():
    q = mod.QueryDict('a=1')
    q.set_qparam(a=0)
    assert str(q) == 'a=0'


def test_query_delete():
    q = mod.QueryDict('a=1&b=2')
    q.del_qparam('a')
    assert str(q) == 'b=2'


def test_query_delete_multiple():
    q = mod.QueryDict('a=1&b=2')
    q.del_qparam('a', 'b')
    assert str(q) == ''


def test_query_delete_chaining():
    q = mod.QueryDict('a=1&b=2')
    q.del_qparam('a').set_qparam(b=0)
    assert str(q) == 'b=0'


def test_query_set_multiple():
    q = mod.QueryDict('a=1&b=2')
    q.set_qparam(a=0, b=0)
    assert str(q) in ['a=0&b=0', 'b=0&a=0']


def test_query_set_chaining():
    q = mod.QueryDict('a=1')
    q.set_qparam(a=0).add_qparam(a=2)
    assert str(q) in ['a=0&a=2', 'a=2&a=0']


def test_quote_dict_preserves_quoted_pairs():
    mapping = {'日': 'a/b %'}
    expected = [('%E6%97%A5', 'a/b%20%25')]
    assert list(mod.quote_dict(mapping).allitems()) == expected
    multi = bottle.MultiDict(mapping)
    multi.append('日', 'é')
    assert list(mod.quote_dict(multi).allitems()) == expected + [
        ('%E6%97%A5', '%C3%A9')]


def build_url(rule, params, *, route='target', script_name=''):
    app = bottle.Bottle()
    app.router.add_filter('upper', lambda conf: ('.+', None, str.upper))
    app.router.add_filter('raw', lambda conf: ('.+', None, lambda v: v + conf))
    app.get(rule, name='target')(lambda **kwargs: 'ok')

    @app.get('/build')
    def build():
        return mod.quoted_url(route, **params)

    return webtest.TestApp(app).get(
        '/build', extra_environ={'SCRIPT_NAME': script_name}).text


@pytest.mark.parametrize(('value', 'encoded'), [
    ('日本語', '%E6%97%A5%E6%9C%AC%E8%AA%9E'),
    ('한국어', '%ED%95%9C%EA%B5%AD%EC%96%B4'),
    ('中文', '%E4%B8%AD%E6%96%87'),
    ('café', 'caf%C3%A9'),
    ('🍣', '%F0%9F%8D%A3'),
    ('a b', 'a%20b'),
    ('a/b', 'a%2Fb'),
    ('a+b', 'a%2Bb'),
    ('%', '%25'),
    ('%20', '%2520'),
    ('%2F', '%252F'),
    ('%25', '%2525'),
    ('100%', '100%25'),
    ('%FF', '%25FF'),
    ('?#&=', '%3F%23%26%3D'),
    ('', ''),
])
@pytest.mark.usefixtures('bottle_context')
def test_quoted_url_query(value, encoded):
    url = build_url('/search', {'q': value})
    assert url == '/search?q=' + encoded
    assert mod.QueryDict(urlparse.urlsplit(url).query)['q'] == value


@pytest.mark.usefixtures('bottle_context')
def test_quoted_url_unicode_key():
    assert build_url('/search', {'日本': 'café'}) == (
        '/search?%E6%97%A5%E6%9C%AC=caf%C3%A9')


@pytest.mark.parametrize(('rule', 'params', 'path'), [
    ('/d/<v>', {'v': '日 %2F?#'}, '/d/%E6%97%A5%20%252F%3F%23'),
    ('/n/<v:int>', {'v': '007'}, '/n/7'),
    ('/f/<v:float>', {'v': '1.20'}, '/f/1.2'),
    ('/p/<v:path>', {'v': 'a/b'}, '/p/a/b'),
    ('/r/<v:re:[a-z]+>', {'v': 'abc'}, '/r/abc'),
    ('/a/<:int>', {'anon0': 3}, '/a/3'),
    ('/u/<v:upper>', {'v': 'ab é'}, '/u/AB%20%C3%A9'),
])
@pytest.mark.usefixtures('bottle_context')
def test_quoted_url_routes(rule, params, path):
    assert build_url(rule, params) == path
    assert build_url(rule, dict(params, q='日'), route=rule,
                     script_name='/sub') == '/sub' + path + '?q=%E6%97%A5'


@pytest.mark.parametrize(('suffix', 'expected'), [
    ('?extra', '/d/a?extra?q=%C3%A9'),
    ('#tag%25', '/d/a#tag%25?q=%25C3%25A9'),
])
@pytest.mark.usefixtures('bottle_context')
def test_quoted_url_raw_filter_delimiters(suffix, expected):
    # A raw delimiter from the filter already changes the URL structure.
    rule = '/d/<v:raw:' + suffix + '>'
    assert build_url(rule, {'v': 'a', 'q': 'é'}) == expected


@pytest.mark.usefixtures('bottle_context')
def test_quoted_url_request_round_trip():
    app = bottle.Bottle()

    @app.get('/detail/<word>', name='detail')
    def detail(word):
        query = mod.QueryDict(bottle.request.query_string)
        return dict(word=word, q=bottle.request.query.getunicode('q'),
                    parsed=query['q'])

    @app.get('/build')
    def build():
        return mod.quoted_url('detail', word='日', q='韓%2F')

    client = webtest.TestApp(app)
    url = client.get('/build').text
    assert url == '/detail/%E6%97%A5?q=%E9%9F%93%252F'
    assert client.get(url).json == dict(word='日', q='韓%2F', parsed='韓%2F')


def test_to_qs():
    q = mod.QueryDict('a=1')
    assert q.to_qs() == '?a=1'


def test_to_qs_unicode():
    for case in (u'かわいい',
                 u'صباح الخير',
                 u'лепо',
                 u'les miserablés',
                 u'nije ćirilica'):
        q = mod.QueryDict(u'a=' + case)
        try:
            assert q.to_qs()
        except Exception as exc:
            pytest.fail("Should not raise: {0}".format(exc))


def test_qs_concat_left():
    qs = mod.QueryDict('a=0')
    assert 'foo' + qs == 'foo?a=0'


def test_qs_conact_right():
    qs = mod.QueryDict('a=0')
    assert qs + '&foo=2' == '?a=0&foo=2'


def test_add_qparam():
    qs = 'a=1&b=3&c=4'
    ret = mod.add_qparam(qs, a='0')
    assert 'a=0' in str(ret)
    assert 'a=1' in str(ret)


def test_add_qparam_unicode_coercion():
    qs = 'a=1&b=3&c=4'
    ret = mod.add_qparam(qs, a=0)
    assert 'a=0' in str(ret)
    assert 'a=1' in str(ret)


def test_add_qparam_chaining():
    qs = 'a=1&b=3&c=4'
    ret = mod.add_qparam(mod.add_qparam(qs, a=0), d=2)
    assert 'a=0' in str(ret)
    assert 'd=2' in str(ret)


def test_add_qparam_default_query_string(bottle_context):
    bottle_context.environ['QUERY_STRING'] = 'a=1&b=2'
    ret = mod.add_qparam(c=3)
    assert 'a=1' in str(ret)
    assert 'b=2' in str(ret)
    assert 'c=3' in str(ret)


def test_set_qparam():
    qs = 'a=1&b=3&c=4'
    ret = mod.set_qparam(qs, a='0')
    assert 'a=0' in str(ret)
    assert 'a=1' not in str(ret)


def test_set_qparam_unicode_coercion():
    qs = 'a=1&b=3&c=4'
    ret = mod.set_qparam(qs, a=0)
    assert 'a=0' in str(ret)
    assert 'a=1' not in str(ret)


def test_set_qparam_multiple():
    qs = 'a=1&b=3&c=4'
    ret = mod.set_qparam(mod.set_qparam(qs, a=2), b=4)
    assert 'a=2' in str(ret)
    assert 'a=1' not in str(ret)
    assert 'b=4' in str(ret)
    assert 'b=3' not in str(ret)


def test_set_qparam_default(bottle_context):
    bottle_context.environ['QUERY_STRING'] = 'a=1&b=2'
    ret = mod.set_qparam(a=2)
    assert 'a=2' in str(ret)
    assert 'b=2' in str(ret)
    assert 'a=1' not in str(ret)


def test_del_qparam():
    qs = 'a=1&b=3&c=4'
    ret = mod.del_qparam(qs, 'a')
    assert 'a=1' not in str(ret)


def test_del_all():
    qs = 'a=1&a=2&b=2'
    ret = mod.del_qparam(qs, 'a')
    assert 'a=1' not in str(ret)
    assert 'a=2' not in str(ret)
    assert 'b=2' in str(ret)


def test_del_qparam_default(bottle_context):
    bottle_context.environ['QUERY_STRING'] = 'a=1&b=2'
    ret = mod.del_qparam(None, 'a')
    assert 'a=1' not in str(ret)
    assert 'b=2' in str(ret)


@pytest.mark.parametrize(('parts', 'expected', 'path', 'with_scheme'), (
    ['http://outernet.is/?query', '//outernet.is', '', False],
    ['http://outernet.is/?query', 'http://outernet.is', '', True],
    ['http://outernet.is/?query', '//outernet.is/suffix', '/suffix', False],
    ['https://outernet.is/?query', '//outernet.is', '', False],
    ['https://outernet.is/?query', 'https://outernet.is', '', True],
    ['https://outernet.is/?query', '//outernet.is/suffix', '/suffix', False],
    ['http://outernet.is:80/?query', 'http://outernet.is', '', True],
    ['https://outernet.is:80/?query', '//outernet.is', '', False],
    ['https://outernet.is:80/?query', 'https://outernet.is', '', True],
    ['http://outernet.is:443/?query', 'http://outernet.is', '', True],
    ['https://outernet.is:443/?query', '//outernet.is', '', False],
    ['https://outernet.is:443/?query', 'https://outernet.is', '', True],
    ['https://outernet.is:443/?query', 'https://outernet.is/path', '/path', True],
    ['http://outernet.is:1234/?query', 'http://outernet.is:1234', '', True],
    ['https://outernet.is:1234/?query', '//outernet.is:1234', '', False],
    ['https://outernet.is:1234/?query', '//outernet.is:1234/path', '/path', False],
))
def test_full_domain(bottle_context, parts, expected, path, with_scheme):
    url = urlparse.urlsplit(parts)
    bottle_context.environ.update({'wsgi.url_scheme': url.scheme, 'HTTP_HOST': url.netloc})
    ret = mod.full_url(path=path, with_scheme=with_scheme)
    assert ret == expected


@pytest.mark.parametrize('encoded, decoded', [
    ('plain', 'plain'),
    ('', ''),
    ('%E6%97%A5%E6%9C%AC', '日本'),
    ('%ED%95%9C%EA%B5%AD', '한국'),
    ('%F0%9F%98%80', '😀'),
    ('a%20b%2Fc%25+%2B', 'a b/c%++'),
])
def test_urlunquote(encoded, decoded):
    assert mod.urlunquote(encoded) == decoded
    assert mod.urlunquote(mod.urlquote(decoded)) == decoded


def test_urlunquote_bytes():
    assert mod.urlunquote(b'%E6%97%A5+%FF') == '日+\ufffd'


@pytest.mark.parametrize('timestamp, fmt, expected', [
    ('2025-08-13T15:04:09', '%d/%m/%Y %H:%M:%S', '13/08/2025 15:04:09'),
    ('2024-02-29', '%Y-%m-%d', '2024-02-29'),
    ('2024-06-01T23:45:00+09:00', '%H:%M %z', '23:45 +0900'),
])
def test_strft(timestamp, fmt, expected):
    assert mod.strft(timestamp, fmt) == expected


@pytest.mark.parametrize('timestamp, error', [('not a date', ValueError), (None, TypeError)])
def test_strft_invalid_input(timestamp, error):
    with pytest.raises(error):
        mod.strft(timestamp, '%Y-%m-%d')


@pytest.mark.parametrize('value, expected', [
    (10, 0), (20, 0), (40, 50), (60, 100), (70, 100), (25.5, 13.75),
])
def test_perc_range(value, expected):
    assert mod.perc_range(value, 20, 60) == expected


def test_perc_range_rounding():
    assert mod.perc_range(2, 0, 3) == 66.67
    assert mod.perc_range(2, 0, 3, rounding=0) == 67
    assert mod.perc_range(2, 0, 3, rounding=3) == 66.667


@pytest.fixture
def url_app(bottle_context):
    return bottle.Bottle()


def test_module_to_qs(url_app):
    @url_app.get('/catalog/items')
    def items():
        return mod.to_qs({'q &': '日本 +&=?#%', 'empty': ''})

    result = webtest.TestApp(url_app).get('/catalog/items?old=1')
    assert result.text == '/catalog/items?q%20%26=%E6%97%A5%E6%9C%AC%20%2B%26%3D%3F%23%25&empty='


def test_module_to_qs_multidict(url_app):
    @url_app.get('/tags')
    def tags():
        params = bottle.MultiDict()
        params.append('tag', 'second')
        params.append('tag', '')
        params.append('tag', 'first')
        return mod.to_qs(params)

    assert webtest.TestApp(url_app).get('/tags').text == '/tags?tag=second&tag=&tag=first'


def test_module_to_qs_decoded_query(url_app):
    @url_app.get('/search')
    def search():
        return mod.to_qs(bottle.request.query.decode())

    result = webtest.TestApp(url_app).get('/search?q=%E6%97%A5+%2B&v=1&v=2')
    assert result.text == '/search?q=%E6%97%A5%20%2B&v=1&v=2'


@pytest.mark.parametrize('origin, html_origin', [
    ('http://example.org:80', 'http://example.org'),
    ('https://example.org:443', 'https://example.org'),
    ('https://example.org:8443', 'https://example.org:8443'),
])
def test_full_url_in_request(url_app, origin, html_origin):
    @url_app.get('/build')
    def build():
        return dict(common=common.full_url('/target'),
                    html=mod.full_url('/target', with_scheme=True))

    result = webtest.TestApp(url_app).get(origin + '/build')
    assert result.json == {'common': origin + '/target', 'html': html_origin + '/target'}


@pytest.mark.parametrize('scheme, host, common_host, html_host', [
    ('http', 'Example.org', 'example.org', 'Example.org'),
    ('https', '192.0.2.1:443', '192.0.2.1:443', '192.0.2.1'),
    ('http', '[::1]', '[::1]', '[::1]'),
    ('http', '[::1]:8080', '[::1]:8080', '[::1]:8080'),
    ('http', '[2001:db8::1]:80', '[2001:db8::1]:80', '[2001:db8::1]'),
    ('https', '[2001:db8::2]:443', '[2001:db8::2]:443', '[2001:db8::2]'),
    ('https', '[2001:db8:1:2:3:4:5:6]:8443',
     '[2001:db8:1:2:3:4:5:6]:8443', '[2001:db8:1:2:3:4:5:6]:8443'),
])
def test_full_url_host(url_app, scheme, host, common_host, html_host):
    path = '/sub/x?q=a%20b&x=1'

    @url_app.get('/build')
    def build():
        return dict(common=common.full_url(path), metadata=Metadata.make_full(path),
                    html=mod.full_url(path, True), relative=mod.full_url(path),
                    origin=mod.full_url())

    result = webtest.TestApp(url_app).get(
        '/build?old=1', headers={'Host': host},
        extra_environ={'wsgi.url_scheme': scheme, 'SCRIPT_NAME': '/sub'})
    absolute = scheme + '://' + common_host + path
    assert result.json == {
        'common': absolute, 'metadata': absolute,
        'html': scheme + '://' + html_host + path,
        'relative': '//' + html_host + path, 'origin': '//' + html_host,
    }


@pytest.mark.parametrize('server, port, expected', [
    ('example.org', '80', 'example.org'),
    ('192.0.2.1', '8080', '192.0.2.1:8080'),
    ('::1', '80', '[::1]'),
    ('2001:db8::1', '8080', '[2001:db8::1]:8080'),
    ('[::1]', '8080', '[::1]:8080'),
])
def test_full_url_without_host(url_app, server, port, expected):
    @url_app.get('/build')
    def build():
        return dict(common=common.full_url('/x'), html=mod.full_url('/x', True))

    def without_host(environ, start_response):
        environ.pop('HTTP_HOST', None)
        environ.update(SERVER_NAME=server, SERVER_PORT=port)
        return url_app(environ, start_response)

    result = webtest.TestApp(without_host).get('/build')
    url = 'http://' + expected + '/x'
    assert result.json == {'common': url, 'html': url}
