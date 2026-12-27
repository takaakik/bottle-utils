"""
test_i18n.py: Unit tests for ``bottle_utils.i18n`` module

Bottle Utils
2014 Outernet Inc <hello@outernet.is>
All rights reserved

Licensed under BSD license. See ``LICENSE`` file in the source directory.
"""

import gettext
from collections import UserDict
from collections.abc import MutableMapping
from types import MappingProxyType
from unittest import mock
from urllib.parse import urlsplit

import bottle
import pytest
import webtest

import bottle_utils.i18n as mod


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setattr(bottle.BaseTemplate, 'defaults', {})
    return bottle.Bottle()


@pytest.fixture
def req(app, monkeypatch):
    req = bottle.BaseRequest({'bottle.app': app})
    monkeypatch.setattr(mod, 'request', req)
    return req


def is_lazy(obj):
    return hasattr(obj, '_eval')


def test_dummy_gettext():
    _ = mod.dummy_gettext
    assert _('foo') == 'foo', "Should parrot 'foo'"
    assert _('bar') == 'bar', "Should parrot 'bar'"


def test_dummy_ngettext():
    _ = mod.dummy_ngettext
    assert _('foo', 'foos', 1) == 'foo', "Should return 'foo'"
    assert _('foo', 'foos', 2) == 'foos', "Should return 'foos'"


def test_dummy_pgettext():
    assert mod.dummy_pgettext('foo', 'bar') == 'bar'


def test_dummy_npgettext():
    assert mod.dummy_npgettext('foo', 'bar', 'baz', 1) == 'bar'
    assert mod.dummy_npgettext('foo', 'bar', 'baz', 2) == 'baz'


def test_lazy_gettext():
    _ = mod.lazy_gettext
    s = _('foo')
    assert is_lazy(s), "Should be a lazy object"


def test_gettext_string():
    _ = mod.lazy_ngettext
    s = _('foo', 'foos', 1)
    assert is_lazy(s), "Should be a lazy object"


@pytest.mark.parametrize('plural', [False, True])
def test_lazy_translation_request(req, plural):
    req.gettext = mock.create_autospec(gettext.NullTranslations, instance=True)
    translate = req.gettext.ngettext if plural else req.gettext.gettext
    translate.return_value = '日本語'
    args = ('singular', 'plural', 1) if plural else ('foo',)
    factory = mod.lazy_ngettext if plural else mod.lazy_gettext
    with mock.patch.object(mod, 'to_unicode', wraps=mod.to_unicode) as convert:
        text = factory(*args)
        translate.assert_not_called()
        convert.assert_not_called()
        assert str(text) == '日本語'
        translate.assert_called_once_with(*args)
        convert.assert_called_once_with('日本語')


@mock.patch.object(mod, 'lazy_gettext', wraps=mod.lazy_gettext)
def test_lazy_pgettext(lazy_gettext, req):
    req.gettext = gettext.NullTranslations()
    ret = mod.lazy_pgettext('foo', 'bar')
    lazy_gettext.assert_called_once_with(
        '%s%s%s' % ('foo', mod.CONTEXT_SEPARATOR, 'bar'))
    assert is_lazy(ret)
    assert str(ret) == 'foo' + mod.CONTEXT_SEPARATOR + 'bar'


@mock.patch.object(mod, 'lazy_ngettext', wraps=mod.lazy_ngettext)
def test_lazy_npgettext(lazy_ngettext, req):
    req.gettext = gettext.NullTranslations()
    ret = mod.lazy_npgettext('foo', 'bar', 'baz', 1)
    lazy_ngettext.assert_called_once_with(
        '%s%s%s' % ('foo', mod.CONTEXT_SEPARATOR, 'bar'),
        '%s%s%s' % ('foo', mod.CONTEXT_SEPARATOR, 'baz'),
        1)
    assert is_lazy(ret)
    assert str(ret) == 'foo' + mod.CONTEXT_SEPARATOR + 'bar'


@pytest.mark.parametrize('path, query, expected', [
    ('/', '', '/'),
    ('/foo/bar', '', '/foo/bar'),
    ('/foo/bar', 'foo=bar', '/foo/bar?foo=bar'),
])
def test_full_path(req, path, query, expected):
    req.environ.update(PATH_INFO=path, QUERY_STRING=query)
    assert mod.full_path() == expected


def test_i18n_returns_lazy():
    s = mod.i18n_path('/foo', 'en_US')
    assert is_lazy(s), "Should be a lazy object"


@pytest.mark.parametrize('locale', ['en_US', 'es_ES'])
def test_i18n_path(req, locale):
    path = mod.i18n_path('/foo')
    req.locale = locale
    assert path == '/' + locale + '/foo'


def test_i18n_custom_locale(req):
    req.locale = 'en_US'
    s = mod.i18n_path('/foo', locale='es_ES')
    assert s == '/es_ES/foo', "Should return specified locale instead"


def test_i18n_current_path(req):
    req.environ.update(PATH_INFO='/foo/bar/baz', QUERY_STRING='foo=bar')
    s = mod.i18n_path(locale='en_US')
    assert s == '/en_US/foo/bar/baz?foo=bar', "Should return localized path"


def test_i18n_url_returns_lazy():
    s = mod.i18n_url('foo', bar=2)
    assert is_lazy(s), "Should be a lazy object"


@pytest.mark.parametrize('params, expected', [
    ({}, '/en/foo/2/'),
    ({'locale': 'es'}, '/es/foo/2/'),
])
def test_i18n_url_route(app, params, expected):
    app.get('/foo/<bar>/', name='foo')(lambda bar: bar)

    @app.get('/build')
    def build_url():
        bottle.request.locale = 'en'
        url = mod.i18n_url('foo', bar=2, **params)
        build.assert_not_called()
        return dict(matches=url == expected)

    with mock.patch.object(mod, 'quoted_url', wraps=mod.quoted_url) as build:
        assert webtest.TestApp(app).get('/build').json == {'matches': True}
        build.assert_called_once_with('foo', bar=2)


def test_i18n_url_with_encoded_query(app):
    app.get('/detail/<word>', name='detail')(lambda word: word)

    @app.get('/build')
    def build():
        bottle.request.locale = 'ja'
        args = dict(word='é', q='日')
        suffix = '/sub/detail/%C3%A9?q=%E6%97%A5'
        current = mod.i18n_url('detail', **args)
        override = mod.i18n_url('detail', locale='fr', **args)
        return dict(current=current == '/ja' + suffix,
                    override=override == '/fr' + suffix)

    response = webtest.TestApp(app).get(
        '/build', extra_environ={'SCRIPT_NAME': '/sub'})
    assert response.json == dict(current=True, override=True)


@mock.patch.object(mod, 'template', autospec=True)
def test_i18n_view_mapping_results(template, req):
    assert mod.DictMixin is MutableMapping
    req.locale = 'EN'
    view = mod.i18n_view('page', title='default', page=1)
    data = UserDict(title='custom')
    view(lambda: data)()
    template.assert_called_once_with('page_en', title='custom', page=1)
    assert data == {'title': 'custom'}
    readonly = MappingProxyType(data)
    assert view(lambda: readonly)() is readonly


def test_api_version():
    assert mod.I18NPlugin.api == 2, "Should be version 2"


@pytest.fixture
def translation():
    with mock.patch.object(gettext, 'translation', autospec=True,
                           return_value=gettext.NullTranslations()) as load:
        yield load


def test_initialization_attrs(app, translation):
    langs = [('foo', 'bar')]
    plugin = mod.I18NPlugin(app, langs, default_locale='foo',
                            locale_dir='nonexistent')
    assert plugin.app is app
    assert plugin.langs == langs
    assert plugin.locales == ['foo']
    assert plugin.default_locale == 'foo'
    assert plugin.domain == 'messages'
    translation.assert_called_once_with('messages', 'nonexistent', languages=['foo'])
    assert plugin.gettext_apis['foo'] is translation.return_value


def test_initialization_update_template_basics(app, translation):
    langs = [('foo', 'bar')]
    defaults = bottle.BaseTemplate.defaults
    with mock.patch.object(bottle.BaseTemplate, 'defaults', wraps=defaults) as spy:
        mod.I18NPlugin(app, langs, default_locale='foo', locale_dir='nonexistent')
    spy.update.assert_called_once_with(defaults)
    assert defaults == {
        '_': mod.lazy_gettext,
        'gettext': mod.lazy_gettext,
        'ngettext': mod.lazy_ngettext,
        'pgettext': mod.lazy_pgettext,
        'npgettext': mod.lazy_npgettext,
        'i18n_path': mod.i18n_path,
        'i18n_url': mod.i18n_url,
        'languages': langs,
    }


@pytest.mark.parametrize('disabled', [False, True])
def test_plugin_installation(app, translation, disabled):
    with mock.patch.object(app, 'install', wraps=app.install) as install:
        plugin = mod.I18NPlugin(app, [('foo', 'bar')], 'foo', 'nonexistent',
                                noplugin=disabled)
        if disabled:
            install.assert_not_called()
        else:
            install.assert_called_once_with(plugin)
    assert (plugin in app.plugins) is not disabled


def test_initialization_warn(app, translation):
    translation.side_effect = OSError('Missing catalog')
    langs = [('foo', 'bar'), ('bar', 'baz')]
    with pytest.warns(mod.I18NWarning) as warnings:
        plugin = mod.I18NPlugin(app, langs, 'foo', 'nonexistent', noplugin=True)
    assert [str(w.message) for w in warnings] == [
        "No MO file found for 'foo' locale",
        "No MO file found for 'bar' locale",
    ]
    assert plugin.gettext_apis == {'foo': gettext, 'bar': gettext}


@pytest.fixture
def client(app, translation):
    english = gettext.NullTranslations()
    french = mock.create_autospec(gettext.NullTranslations, instance=True)
    french.gettext.return_value = 'Bonjour'
    translation.side_effect = [english, french]
    plugin = mod.I18NPlugin(app, [('en', 'English'), ('fr', 'Français')],
                            'en', 'nonexistent')
    greeting = mod.lazy_gettext('Hello')

    @app.get('/page')
    def page():
        return dict(locale=bottle.request.locale, path=bottle.request.original_path,
                    greeting=str(greeting))

    @app.get('/plain', no_i18n=True)
    def plain():
        return dict(locale=bottle.request.locale, greeting=str(greeting))

    return webtest.TestApp(plugin)


def test_locale_redirect_and_cookie(client):
    first = client.get('/page', status=302)
    assert urlsplit(first.location).path == '/en/page'
    assert first.follow().json == dict(locale='en', path='/en/page', greeting='Hello')
    assert client.cookies['locale'] == 'en'
    assert client.get('/FR/page').json == dict(locale='fr', path='/FR/page',
                                               greeting='Bonjour')
    assert client.cookies['locale'] == 'fr'
    again = client.get('/page', status=302)
    assert urlsplit(again.location).path == '/fr/page'
    assert again.follow().json['greeting'] == 'Bonjour'
    assert client.get('/en/page').json['greeting'] == 'Hello'


@pytest.mark.parametrize('path, changes, current, following', [
    ('/en/change', ('fr',), 'Hello', 'Bonjour'),
    ('/fr/change', ('en',), 'Bonjour', 'Hello'),
    ('/fr/change', ('fr',), 'Bonjour', 'Bonjour'),
    ('/en/change', ('fr', 'en', 'fr'), 'Hello', 'Bonjour'),
    ('/plain-change', ('fr',), 'Hello', 'Bonjour'),
])
def test_set_locale(client, app, path, changes, current, following):
    @app.get('/change')
    @app.get('/plain-change', no_i18n=True)
    def change():
        translator = bottle.request.gettext
        greeting = mod.lazy_gettext('Hello')
        for locale in changes:
            client.app.set_locale(locale)
            assert bottle.request.locale == locale
            assert bottle.request.gettext is translator
        return str(greeting)

    res = client.get(path, status=200)
    assert res.text == current
    final = changes[-1]
    assert client.cookies['locale'] == final
    assert next(iter(client.cookiejar)).path == '/'
    redirect = client.get('/page', status=302)
    assert urlsplit(redirect.location).path == '/' + final + '/page'
    page = redirect.follow(status=200)
    assert page.json['locale'] == final
    assert page.json['greeting'] == following


def test_set_locale_redirect(client, app):
    @app.get('/switch')
    def switch():
        client.app.set_locale('fr')
        bottle.redirect('/page')

    redirect = client.get('/en/switch', status=302)
    assert client.cookies['locale'] == 'fr'
    localized = redirect.follow(status=302)
    assert urlsplit(localized.location).path == '/fr/page'
    assert localized.follow(status=200).json['greeting'] == 'Bonjour'


def test_set_locale_without_existing_locale(client, app):
    # Bypass apply() to exercise the original setter with an unsupported value.
    @app.get('/choose', skip=[client.app])
    def choose():
        client.app.set_locale('zz')
        return bottle.request.locale

    assert client.get('/choose').text == 'zz'
    assert client.cookies['locale'] == 'zz'
    assert urlsplit(client.get('/page', status=302).location).path == '/zz/page'


def test_no_i18n_route(client):
    client.get('/fr/page')
    res = client.get('/plain', status=200)
    assert res.json == dict(locale='fr', greeting='Hello')
    assert 'Set-Cookie' not in res.headers


@pytest.mark.parametrize('query', [
    'empty=&flag',
    'tag=a&other=1&tag=b',
    'q=%e6%97%a5%E6%9C%AC',
    'percent=100%25&literal=%252F&space=a+b%20c',
])
def test_original_path_preserves_query(client, query):
    localized = client.get('/fr/page?' + query, status=200)
    assert localized.json['path'] == '/fr/page?' + query

    redirect = client.get('/page?' + query, status=302)
    location = urlsplit(redirect.location)
    assert location.path == '/fr/page'
    assert location.query == query
    assert redirect.follow().json['path'] == localized.json['path']


def test_default_locale_redirect_with_query(client):
    redirect = client.get('/page?flag&q=%25', status=302)
    assert urlsplit(redirect.location).path == '/en/page'
    assert redirect.follow().json['path'] == '/en/page?flag&q=%25'


def test_no_i18n_query(client, app):
    @app.get('/raw', no_i18n=True)
    def raw():
        return bottle.request.original_path

    res = client.get('/raw?flag&empty=', status=200)
    assert res.text == '/raw?flag&empty='
    assert 'Set-Cookie' not in res.headers


@pytest.mark.parametrize('original, expected', [
    (None, '/sub/page'),
    ('/external/page', '/external/page'),
])
@pytest.mark.parametrize('suffix', ['', '?a=1&a=2'])
def test_original_path_under_script_name(app, translation, original, expected, suffix):
    # Dispatch directly to Bottle so the middleware does not replace ORIGINAL_PATH.
    mod.I18NPlugin(app, [('en', 'English')], 'en', 'nonexistent')

    @app.get('/page')
    def page():
        return bottle.request.original_path

    environ = {'SCRIPT_NAME': '/sub', 'LOCALE': 'en'}
    if original is not None:
        environ['ORIGINAL_PATH'] = original
    res = webtest.TestApp(app).get('/page' + suffix, extra_environ=environ)
    assert res.text == expected + suffix


@pytest.mark.parametrize('locale', ['en', 'fr'])
@mock.patch.object(mod, 'template', autospec=True)
def test_localized_template(template, client, app, locale):
    template.side_effect = lambda name, **data: bottle.SimpleTemplate(
        source=name + ': {{title}} {{page}}').render(**data)

    @app.get('/view')
    @mod.i18n_view('page', title='default', page=1)
    def view():
        return {'title': 'A & B'}

    res = client.get('/' + locale + '/view')
    template.assert_called_once_with('page_' + locale, title='A & B', page=1)
    assert res.text == 'page_' + locale + ': A &amp; B 1'


def _mount(prefix, application):
    def dispatch(environ, start_response):
        path = environ['PATH_INFO']
        if path != prefix and not path.startswith(prefix + '/'):
            start_response('404 Not Found', [('Content-Type', 'text/plain')])
            return [b'Outside mount']
        return application(dict(environ, SCRIPT_NAME=prefix,
                                PATH_INFO=path[len(prefix):]), start_response)
    return dispatch


@pytest.fixture
def mounted_client(app, client):
    environ = bottle.request.environ
    response = bottle.response.copy(cls=bottle.HTTPResponse)
    response.body = bottle.response.body

    @app.get('/', name='index')
    @app.get('/sub/page')
    @app.get('/links', name='links')
    def links():
        req = bottle.request
        prefix = req.script_name.rstrip('/')
        return dict(locale=req.locale, path=req.path, original=req.original_path,
                    current=str(mod.i18n_path()), full=mod.full_path(),
                    named=mod.i18n_url('links', locale='en') == prefix + '/en/links',
                    root=str(mod.i18n_path('/sub?x=1')),
                    explicit=str(mod.i18n_path('/page')),
                    prefixed=str(mod.i18n_path('/sub/page')),
                    similar=str(mod.i18n_path('/submarine')))

    try:
        yield lambda prefix: webtest.TestApp(_mount(prefix, client.app))
    finally:
        bottle.request.bind(environ)
        response.apply(bottle.response)


@pytest.mark.parametrize('prefix', ['', '/sub', '/services/shop'])
def test_mounted_locale_redirect(mounted_client, prefix):
    web = mounted_client(prefix)
    query = '?x=1&tag=&tag=2&flag&q=%252F'
    for locale in ('en', 'fr'):
        redirect = web.get(prefix + '/page' + query, status=302)
        assert urlsplit(redirect.location).path == prefix + '/' + locale + '/page'
        assert urlsplit(redirect.location).query == query[1:]
        page = redirect.follow(status=200)
        assert page.json['locale'] == locale
        assert page.json['path'] == '/' + locale + '/page' + query
        assert web.get(prefix + '/fr/page').json['locale'] == 'fr'
    plain = web.get(prefix + '/plain', status=200)
    assert plain.json == {'locale': 'fr', 'greeting': 'Hello'}
    assert 'Set-Cookie' not in plain.headers


@pytest.mark.parametrize('path', ['/sub', '/sub/', '/sub?x=1', '/sub/?x=1'])
def test_mount_root_redirect(mounted_client, path):
    web = mounted_client('/sub')
    redirect = web.get(path, status=302)
    assert urlsplit(redirect.location).path == '/sub/en/'
    assert urlsplit(redirect.location).query == urlsplit(path).query
    result = redirect.follow(status=200)
    assert result.json['path'] == '/'
    assert result.json['locale'] == 'en'


@pytest.mark.parametrize('path', ['/sub/en', '/sub/en/'])
def test_localized_mount_root(mounted_client, path):
    result = mounted_client('/sub').get(path, status=200)
    assert result.json['path'] == '/'
    assert result.json['current'] == '/sub/en/'


def test_mounted_paths(mounted_client):
    web = mounted_client('/sub')
    assert web.get('/sub/fr/links?x=1').json == {
        'locale': 'fr', 'path': '/links', 'original': '/fr/links?x=1',
        'current': '/sub/fr/links?x=1', 'full': '/sub/links?x=1',
        'named': True, 'explicit': '/sub/fr/page', 'root': '/sub/fr/?x=1',
        'prefixed': '/sub/fr/page', 'similar': '/sub/fr/submarine',
    }
    redirect = web.get('/sub/sub/page', status=302)
    assert urlsplit(redirect.location).path == '/sub/fr/sub/page'
    assert redirect.follow(status=200).json['path'] == '/sub/page'


def test_locale_outside_mount(mounted_client, client, app, monkeypatch):
    # Move the dispatcher inside the middleware, after locale matching.
    monkeypatch.setattr(client.app, 'app', _mount('/sub', app))
    redirect = client.get('/sub/links?x=1', status=302)
    assert urlsplit(redirect.location).path == '/en/sub/links'
    assert redirect.follow(status=200).json['current'] == '/en/sub/links?x=1'


@pytest.fixture
def item_app(mounted_client, app):
    @app.get('/item/<word>', name='item')
    @app.get('/plain/<word>', no_i18n=True)
    def item(word):
        req = bottle.request
        return dict(word=word, locale=req.locale, path=req.path,
                    original=req.original_path, query=req.query_string)

    return mounted_client


@pytest.mark.parametrize('encoded, word', [
    ('simple', 'simple'),
    ('%E6%97%A5', '日'),
    ('%ED%95%9C', '한'),
    ('%E4%B8%AD', '中'),
    ('%F0%9F%98%80', '😀'),
    ('caf%C3%A9', 'café'),
    ('a%20b', 'a b'),
    ('a%2Bb', 'a+b'),
    ('100%25', '100%'),
    ('a%3Fb', 'a?b'),
    ('a%23b', 'a#b'),
    ('%252F', '%2F'),
    ('%2520', '%20'),
])
def test_redirect_encoded_item(item_app, encoded, word):
    web = item_app('')
    query = 'q=%e6%97%a5&k=&k=2&flag&literal=%252F&space=a+b'
    redirect = web.get('/item/' + encoded + '?' + query, status=302)
    location = urlsplit(redirect.headers['Location'])
    assert location.path == '/en/item/' + encoded
    assert location.query == query
    assert location.fragment == ''
    result = redirect.follow(status=200)
    assert result.json == {
        'word': word, 'locale': 'en', 'path': '/item/' + word, 'query': query,
        'original': '/en/item/' + word.encode('utf8').decode('latin1') + '?' + query,
    }


@pytest.mark.parametrize('prefix, encoded', [
    ('/sub', '/sub'),
    ('/services/my shop', '/services/my%20shop'),
    ('/日/é?#', '/%E6%97%A5/%C3%A9%3F%23'),
])
def test_redirect_encoded_mount(item_app, prefix, encoded):
    web = item_app(prefix.encode('utf8').decode('latin1'))
    item = '/item/a%3Fb%23c'
    localized = encoded + '/fr' + item
    assert web.get(localized, status=200).json['word'] == 'a?b#c'
    redirect = web.get(encoded + item, status=302)
    assert urlsplit(redirect.location).path == localized
    assert redirect.follow(status=200).json['word'] == 'a?b#c'
    plain = web.get(encoded + '/plain/a%3Fb', status=200)
    assert plain.json['word'] == 'a?b'
    assert 'Set-Cookie' not in plain.headers


def test_encoded_item_outside_mount(item_app, client, app, monkeypatch):
    monkeypatch.setattr(client.app, 'app', _mount('/my shop', app))
    redirect = client.get('/my%20shop/item/%252F', status=302)
    assert urlsplit(redirect.location).path == '/en/my%20shop/item/%252F'
    assert redirect.follow(status=200).json['word'] == '%2F'


def test_explicit_and_named_encoded_urls(item_app, app):
    @app.get('/build')
    def build():
        expected = '/sub/en/item/100%25'
        return dict(explicit=str(mod.i18n_path('/item/100%25')),
                    named=mod.i18n_url('item', word='100%') == expected)

    result = item_app('/sub').get('/sub/en/build')
    assert result.json == {'explicit': '/sub/en/item/100%25', 'named': True}
