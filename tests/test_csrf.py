"""
test_csrf.py: Unit tests for ``bottle_utils.csrf`` module

Bottle Utils
2014 Outernet Inc <hello@outernet.is>
All rights reserved

Licensed under BSD license. See ``LICENSE`` file in the source directory.
"""

import hmac
import re
from http.cookiejar import CookieJar
from http.cookies import SimpleCookie
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

import bottle
import pytest
from webtest import TestApp
from webtest.forms import Hidden

from bottle_utils.csrf import *

MOD = 'bottle_utils.csrf.'
MOCK_CONF = ('foo', 'bar', '/foo/bar', 200)


@mock.patch(MOD + 'request')
def test_getting_config(request):
    request.app.config = {
        'csrf.secret': 'foo',
        'csrf.token_name': 'bar',
        'csrf.path': '/foo/bar',
        'csrf.expires': '200'
    }
    secret, name, path, expires = get_conf()
    assert secret == 'foo'
    assert name == 'bar'
    assert path == '/foo/bar'
    assert expires == 200


@mock.patch(MOD + 'request')
def test_getting_defaults(request):
    request.app.config = {'csrf.secret': 'foo'}
    secret, name, path, expires = get_conf()
    assert secret == 'foo'
    assert name == '_csrf_token'
    assert path == '/'
    assert expires == 600


@mock.patch(MOD + 'request')
def test_getting_config_fails_with_no_secret(request):
    request.app.config = {}
    try:
        secret, name, path, expires = get_conf()
    except KeyError:
        assert True
        return
    assert False, "KeyError was not raised"


@mock.patch(MOD + 'request')
def test_expires_defaults_if_non_numeric(request):
    request.app.config = {
        'csrf.secret': 'foo',
        'csrf.expires': 'abc'
    }
    _, _, _, expires = get_conf()
    assert expires == 600


@mock.patch(MOD + 'get_conf')
@mock.patch(MOD + '_secrets.token_hex')
@mock.patch(MOD + 'response')
@mock.patch(MOD + 'request')
def test_generate_token(request, response, token_hex, get_conf):
    get_conf.return_value = MOCK_CONF
    token_hex.return_value = 'abc'
    generate_csrf_token()
    token_hex.assert_called_once_with(32)
    response.set_cookie.assert_called_once_with('bar', 'abc',
                                                path='/foo/bar',
                                                secret='foo', max_age=200)
    assert request.csrf_token == 'abc'


@mock.patch(MOD + 'get_conf', return_value=MOCK_CONF)
@mock.patch(MOD + 'response')
@mock.patch(MOD + 'request')
def test_generated_token_format(request, response, get_conf):
    generate_csrf_token()
    token = request.csrf_token
    assert isinstance(token, str)
    assert re.fullmatch(r'[0-9a-f]{64}', token)
    assert response.set_cookie.call_args.args[1] == token


@mock.patch(MOD + 'get_conf')
@mock.patch(MOD + 'generate_csrf_token')
@mock.patch(MOD + 'response')
@mock.patch(MOD + 'request')
def test_new_csrf_token(request, response, generate_csrf_token, get_conf):
    get_conf.return_value = ('foo', 'bar', '/foo/bar', 200)
    request.get_cookie.return_value = None
    handler = mock.Mock()
    handler.__name__ = 'foo'
    handler = csrf_token(handler)
    handler()
    assert generate_csrf_token.called


@mock.patch(MOD + 'get_conf')
@mock.patch(MOD + 'generate_csrf_token')
@mock.patch(MOD + 'response')
@mock.patch(MOD + 'request')
def test_old_csrf_token(request, response, generate_csrf_token, get_conf):
    get_conf.return_value = MOCK_CONF
    request.get_cookie.return_value = b'abc'
    handler = mock.Mock()
    handler.__name__ = 'foo'
    handler = csrf_token(handler)
    handler()
    assert not generate_csrf_token.called
    assert request.csrf_token == 'abc'
    response.set_cookie.assert_called_once_with(mock.ANY, 'abc',
                                                path=mock.ANY,
                                                secret=mock.ANY,
                                                max_age=mock.ANY)

@mock.patch(MOD + 'get_conf')
@mock.patch(MOD + 'generate_csrf_token')
@mock.patch(MOD + 'response')
@mock.patch(MOD + 'request')
def test_cache_header(request, response, generate_csrf_token, get_conf):
    get_conf.return_value = MOCK_CONF
    response.headers = {}
    handler = mock.Mock()
    handler.__name__ = 'foo'
    handler = csrf_token(handler)
    handler()
    assert 'Cache-Control' in response.headers
    assert response.headers['Cache-Control'] == (
        'no-cache, max-age=0, must-revalidate, no-store')


@mock.patch(MOD + 'get_conf')
@mock.patch(MOD + 'request')
@mock.patch(MOD + 'abort')
def test_protect_no_token(abort, request, get_conf):
    get_conf.return_value = MOCK_CONF
    request.get_cookie.return_value = None
    abort.side_effect = bottle.HTTPResponse
    handler = mock.Mock()
    handler.__name__ = 'foo'
    handler = csrf_protect(handler)
    try:
        handler()
        assert False, 'Should have raised HTTPResponse'
    except bottle.HTTPResponse:
        pass
    abort.assert_called_once_with(403, mock.ANY)


@pytest.mark.parametrize('submitted', [None, b'abd'], ids=['missing', 'mismatch'])
@mock.patch(MOD + 'get_conf')
@mock.patch(MOD + 'request')
def test_protect_invalid_form_token(request, get_conf, submitted):
    get_conf.return_value = MOCK_CONF
    request.get_cookie.return_value = b'abc'
    request.forms.get.return_value = submitted
    handler = mock.Mock()
    handler.__name__ = 'foo'
    with pytest.raises(bottle.HTTPError) as exc:
        csrf_protect(handler)()
    handler.assert_not_called()
    assert exc.value.status_code == 403
    assert exc.value.body == 'The form you submitted is invalid or has expired'
    assert_deleted_cookie(exc.value.headerlist, 'bar', '/foo/bar')


@mock.patch(MOD + 'get_conf')
@mock.patch(MOD + 'generate_csrf_token')
@mock.patch(MOD + 'request')
def test_protect_good_token(request, generate_csrf_token, get_conf):
    get_conf.return_value = MOCK_CONF
    request.get_cookie.return_value = b'abc'
    request.forms.get.return_value = b'abc'
    func = mock.Mock()
    func.__name__ = 'foo'
    handler = csrf_protect(func)
    handler()
    assert generate_csrf_token.called
    assert func.called


@mock.patch(MOD + 'get_conf')
@mock.patch(MOD + 'request')
def test_csrf_tag(request, get_conf):
    get_conf.return_value = MOCK_CONF
    request.csrf_token = 'abc'
    s = csrf_tag()
    assert s.startswith('<input') and s.endswith('>')
    assert 'value="abc"' in s
    assert 'name="bar"' in s
    assert 'type="hidden"' in s

# Integration tests

@pytest.fixture
def form_client():
    app = bottle.Bottle()
    app.config['csrf.secret'] = 'foo'

    @app.get('/csrf_token')
    @app.get('/csrf_token_other')
    @csrf_token
    def form_view():
        return bottle.template('<form method="POST">{{! csrf_tag() }}</form>',
                               csrf_tag=csrf_tag)

    @app.post('/csrf_token')
    @csrf_protect
    def post_view():
        return 'success'

    @app.post('/csrf_token_other')
    @csrf_protect
    def other_post_view():
        return 'success other'

    return TestApp(app, cookiejar=CookieJar())


@pytest.mark.parametrize('path, expected', [
    ('/csrf_token', 'success'),
    ('/csrf_token_other', 'success other'),
])
def test_csrf_token(form_client, path, expected):
    res = form_client.get(path)
    assert '_csrf_token' in form_client.cookies
    token = form_client.cookies['_csrf_token']
    assert 'Path=/' in res.headers['Set-Cookie'].split('; ')
    assert isinstance(res.form['_csrf_token'], Hidden)
    assert res.form['_csrf_token'].value
    res = res.form.submit()
    assert res.status == '200 OK'
    assert res.text == expected
    # New token is set
    assert form_client.cookies['_csrf_token'] != token


def test_csrf_subdirectory_cookie():
    app = bottle.Bottle()
    app.config.update({'csrf.secret': 'foo', 'csrf.path': '/sub'})

    @app.get('/sub/form')
    @csrf_token
    def form():
        return request.csrf_token

    @app.post('/sub/submit')
    @app.post('/outside')
    @csrf_protect
    def submit():
        return 'success'

    client = TestApp(app)
    res = client.get('/sub/form')
    assert 'Path=/sub' in res.headers['Set-Cookie'].split('; ')
    assert client.get('/sub/form').text == res.text
    data = {CSRF_TOKEN: res.text}
    client.post('/outside', data, status=403)
    accepted = client.post('/sub/submit', data)
    assert accepted.text == 'success'
    assert 'Path=/sub' in accepted.headers['Set-Cookie'].split('; ')
    client.post('/sub/submit', data, status=403)


def assert_deleted_cookie(headers, name, path):
    values = [v for k, v in headers if k.lower() == 'set-cookie']
    assert len(values) == 1
    cookie = SimpleCookie(values[0])[name]
    assert cookie.value == ''
    assert cookie['path'] == path
    assert cookie['max-age'] == '-1'
    assert cookie['expires'] == 'Thu, 01 Jan 1970 00:00:00 GMT'


def csrf_client(path='/', name=CSRF_TOKEN, custom_error=False):
    app = bottle.Bottle()
    app.config.update({'csrf.secret': 'test-secret', 'csrf.path': path,
                       'csrf.token_name': name})

    @app.get('/sub/form')
    @csrf_token
    def form():
        return request.csrf_token

    @app.post('/sub/submit')
    @csrf_protect
    def submit():
        return request.csrf_token

    @app.post('/sub/redirect')
    @csrf_protect
    def redirect_after_submit():
        bottle.redirect('/sub/form', code=303)

    if custom_error:
        @app.error(403)
        def forbidden(error):
            return 'Custom: ' + error.body

    return TestApp(app)


@pytest.mark.parametrize(('path', 'name'), [('/', CSRF_TOKEN), ('/sub', 'custom')])
@pytest.mark.parametrize('submitted', [None, '', 'invalid'])
def test_invalid_form_deletes_cookie(path, name, submitted):
    client = csrf_client(path, name)
    client.set_cookie('unrelated', 'keep')
    unrelated = client.cookies['unrelated']
    original = client.get('/sub/form').text
    assert name in client.cookies
    data = {} if submitted is None else {name: submitted}
    res = client.post('/sub/submit', data, status=403)
    assert_deleted_cookie(res.headerlist, name, path)
    assert client.cookies == {'unrelated': unrelated}
    assert client.get('/sub/form').text != original
    assert name in client.cookies


def test_custom_forbidden_handler_keeps_deletion():
    client = csrf_client(custom_error=True)
    client.get('/sub/form')
    res = client.post('/sub/submit', {}, status=403)
    assert res.text == 'Custom: The form you submitted is invalid or has expired'
    assert_deleted_cookie(res.headerlist, CSRF_TOKEN, '/')
    assert CSRF_TOKEN not in client.cookies


def test_missing_or_invalid_signature_does_not_delete_cookie():
    client = csrf_client()
    res = client.post('/sub/submit', {CSRF_TOKEN: 'invalid'}, status=403)
    assert 'Set-Cookie' not in res.headers
    token = client.get('/sub/form').text
    cookie = next(iter(client.cookiejar))
    cookie.value = cookie.value.replace('!', '!X', 1)
    res = client.post('/sub/submit', {CSRF_TOKEN: token}, status=403)
    assert 'Set-Cookie' not in res.headers
    assert CSRF_TOKEN in client.cookies
    assert client.get('/sub/form').text != token


def test_stale_tab_deletes_rotated_cookie():
    client = csrf_client()
    first = client.get('/sub/form').text
    second = client.get('/sub/form').text
    assert first == second
    rotated = client.post('/sub/submit', {CSRF_TOKEN: first}).text
    assert rotated != first
    assert client.get('/sub/form').text == rotated
    res = client.post('/sub/submit', {CSRF_TOKEN: second}, status=403)
    assert_deleted_cookie(res.headerlist, CSRF_TOKEN, '/')
    assert CSRF_TOKEN not in client.cookies
    client.post('/sub/submit', {CSRF_TOKEN: rotated}, status=403)
    assert client.get('/sub/form').text != rotated


def test_redirect_keeps_rotated_cookie():
    client = csrf_client()
    original = client.get('/sub/form').text
    res = client.post('/sub/redirect', {CSRF_TOKEN: original}, status=303)
    assert CSRF_TOKEN in client.cookies
    assert res.follow().text != original


@pytest.mark.parametrize('stored_type', ['bytes', 'str'])
@pytest.mark.parametrize('reuse_on_get', [False, True])
@pytest.mark.parametrize('hardened', [False, True])
def test_signed_legacy_cookie(reuse_on_get, stored_type, hardened):
    client = csrf_client()
    token = 'a' * 64

    @client.app.get('/legacy')
    def legacy():
        if stored_type == 'bytes':
            with pytest.warns(DeprecationWarning,
                              match='Pickling of arbitrary objects into cookies is deprecated'):
                response.set_cookie(CSRF_TOKEN, token.encode('ascii'),
                                    secret='test-secret', path='/')
        else:
            response.set_cookie(CSRF_TOKEN, token, secret='test-secret', path='/')
        return 'ok'

    @client.app.get('/type')
    def cookie_type():
        return type(request.get_cookie(CSRF_TOKEN, secret='test-secret')).__name__

    root = 'https://localhost' if hardened else 'http://localhost'
    client.get(root + '/legacy')
    assert client.get(root + '/type').text == stored_type
    if hardened:
        client.app.config.update({'csrf.secure': True, 'csrf.httponly': True,
                                  'csrf.samesite': 'Lax'})
    if reuse_on_get:
        reused = client.get(root + '/sub/form')
        assert reused.text == token
        assert client.get(root + '/type').text == 'str'
        if hardened:
            assert_cookie_options(reused, CSRF_TOKEN, '/', True, True, 'lax')
    updated = client.post(root + '/sub/submit', {CSRF_TOKEN: token})
    assert updated.text != token
    assert client.get(root + '/type').text == 'str'
    if hardened:
        assert_cookie_options(updated, CSRF_TOKEN, '/', True, True, 'lax')


@pytest.mark.parametrize('secret', [
    None, '', b'', ' ', '\t\n', '　', b' \t', 0, 1, -1, 1.5, False, True,
    [], {}, bytearray(b'private'), 'private\ud800',
])
@mock.patch(MOD + 'request')
def test_invalid_secret(request, secret):
    request.app.config = {'csrf.secret': secret}
    with pytest.raises(ValueError) as exc:
        get_conf()
    reason = 'UTF-8 encodable' if secret == 'private\ud800' else 'a non-blank str or bytes'
    assert str(exc.value) == f'csrf.secret must be {reason}'


@mock.patch(MOD + 'request')
def test_secret_error_precedes_invalid_expiry(request):
    request.app.config = {'csrf.secret': None, 'csrf.expires': None}
    with pytest.raises(ValueError, match='csrf.secret'):
        get_conf()


@pytest.mark.parametrize('secret', [
    'x', b'x', '日本語', b'\xff\x00', ' key ', b' key ', b'\xc2\xa0',
])
def test_secret_preserved_for_signed_cookie(secret):
    client = csrf_client()
    client.app.config['csrf.secret'] = secret

    @client.app.get('/check')
    def check():
        assert get_conf()[0] is secret
        return request.get_cookie(CSRF_TOKEN, secret=secret)

    token = client.get('/sub/form').text
    assert client.get('/check').text == token
    rotated = client.post('/sub/submit', {CSRF_TOKEN: token}, status=200).text
    cookie = next(iter(client.cookiejar))
    cookie.value = cookie.value.replace('!', '!X', 1)
    client.post('/sub/submit', {CSRF_TOKEN: rotated}, status=403)


@pytest.mark.parametrize('stored', ['abc', b'abc'])
@pytest.mark.parametrize('submitted', ['abc', b'abc', 'abd', b'abd'])
@mock.patch(MOD + 'generate_csrf_token')
@mock.patch(MOD + 'get_conf', return_value=MOCK_CONF)
@mock.patch(MOD + 'request')
def test_compare_ascii_tokens(request, get_conf, generate, stored, submitted):
    request.get_cookie.return_value = stored
    request.forms.get.return_value = submitted
    handler = csrf_protect(lambda: 'ok')
    text = submitted.decode('ascii') if isinstance(submitted, bytes) else submitted
    with mock.patch('hmac.compare_digest', wraps=hmac.compare_digest) as compare:
        if text == 'abc':
            assert handler() == 'ok'
            generate.assert_called_once_with()
        else:
            with pytest.raises(bottle.HTTPError) as exc:
                handler()
            assert exc.value.status_code == 403
            generate.assert_not_called()
        compare.assert_called_once_with(text, 'abc')


@pytest.mark.parametrize('value', [
    None, '', b'', '日', '🍣', '\udcff', b'\xff', b'\xc3\x28', 123, [], {},
    bytearray(b'abc'), object(),
])
@mock.patch(MOD + 'get_conf', return_value=MOCK_CONF)
@mock.patch(MOD + 'request')
def test_invalid_form_token_types(request, get_conf, value):
    request.get_cookie.return_value = 'abc'
    request.forms.get.return_value = value
    with pytest.raises(bottle.HTTPError) as exc:
        csrf_protect(lambda: 'ok')()
    assert exc.value.status_code == 403
    assert_deleted_cookie(exc.value.headerlist, 'bar', '/foo/bar')


@pytest.mark.parametrize('body', ['custom=%E6%97%A5', 'custom=%FF%C3%28'])
def test_non_ascii_form_body(body):
    client = csrf_client('/sub', 'custom')
    client.get('/sub/form')
    res = client.post('/sub/submit', body, status=403,
                      content_type='application/x-www-form-urlencoded')
    assert_deleted_cookie(res.headerlist, 'custom', '/sub')
    assert 'custom' not in client.cookies


@pytest.mark.parametrize('value', ['日', b'\xff', 123, '', b''])
def test_invalid_signed_token(value):
    client = csrf_client()

    @client.app.get('/seed')
    def seed():
        if isinstance(value, str):
            response.set_cookie(CSRF_TOKEN, value, secret='test-secret', path='/')
        else:
            with pytest.warns(DeprecationWarning,
                              match='Pickling of arbitrary objects into cookies is deprecated'):
                response.set_cookie(CSRF_TOKEN, value, secret='test-secret', path='/')
        return 'ok'

    client.get('/seed')
    res = client.post('/sub/submit', {CSRF_TOKEN: '123'}, status=403)
    if value:
        assert_deleted_cookie(res.headerlist, CSRF_TOKEN, '/')
    else:
        assert 'Set-Cookie' not in res.headers
    client.get('/seed')
    token = client.get('/sub/form').text
    assert re.fullmatch(r'[0-9a-f]{64}', token)
    assert client.get('/sub/form').text == token


@pytest.mark.parametrize('name', ['secure', 'httponly'])
@pytest.mark.parametrize(('value', 'enabled'), [
    (True, True), (False, False), ('true', True), ('false', False),
    ('yes', True), ('no', False), ('on', True), ('off', False),
    ('1', True), ('0', False), (' TRUE ', True), (' False ', False),
])
@mock.patch(MOD + 'request')
@mock.patch(MOD + 'response')
def test_cookie_bool_options(response, request, name, value, enabled):
    request.app.config = {'csrf.secret': 'test', 'csrf.' + name: value,
                          'csrf.samesite': None}
    generate_csrf_token()
    kwargs = response.set_cookie.call_args.kwargs
    assert 'samesite' not in kwargs
    if enabled:
        assert kwargs[name] is True
    else:
        assert name not in kwargs


@pytest.mark.parametrize('key', ['csrf.secure', 'csrf.httponly', 'csrf.samesite'])
@pytest.mark.parametrize('value', [0, 1, '', ' ', 'invalid', b'true', [], {}])
@mock.patch(MOD + 'request')
def test_invalid_cookie_settings(request, key, value):
    request.app.config = {'csrf.secret': 'test', key: value}
    assert get_conf() == ('test', CSRF_TOKEN, '/', 600)
    with pytest.raises(ValueError, match=key):
        generate_csrf_token()


@pytest.mark.parametrize('settings', [
    {'csrf.secure': None}, {'csrf.httponly': None},
    {'csrf.samesite': True}, {'csrf.samesite': False},
    {'csrf.samesite': 'None'},
    {'csrf.samesite': ' none ', 'csrf.secure': 'false'},
])
@mock.patch(MOD + 'request')
def test_invalid_cookie_combinations(request, settings):
    request.app.config = {'csrf.secret': 'test', **settings}
    with pytest.raises(ValueError):
        generate_csrf_token()


def assert_cookie_options(res, name, path, secure, httponly, samesite,
                          deleted=False):
    cookie = SimpleCookie(res.headers['Set-Cookie'])[name]
    assert cookie['path'] == path
    assert cookie['max-age'] == ('-1' if deleted else '600')
    assert bool(cookie['secure']) is secure
    assert bool(cookie['httponly']) is httponly
    assert cookie['samesite'].lower() == samesite
    if deleted:
        assert_deleted_cookie(res.headerlist, name, path)


@pytest.mark.parametrize(('path', 'name'), [('/', CSRF_TOKEN), ('/sub', 'custom')])
@pytest.mark.parametrize(('scheme', 'settings', 'flags'), [
    ('http', {}, (False, False, '')),
    ('https', {'csrf.secure': False, 'csrf.httponly': False,
               'csrf.samesite': None}, (False, False, '')),
    ('http', {'csrf.httponly': True, 'csrf.samesite': ' LAX '},
     (False, True, 'lax')),
    ('https', {'csrf.secure': True, 'csrf.httponly': True,
               'csrf.samesite': 'Lax'}, (True, True, 'lax')),
    ('https', {'csrf.secure': 'on', 'csrf.httponly': '1',
               'csrf.samesite': 'STRICT'}, (True, True, 'strict')),
    ('https', {'csrf.secure': True, 'csrf.samesite': 'None'},
     (True, False, 'none')),
])
def test_cookie_lifecycle(path, name, scheme, settings, flags):
    client = csrf_client(path, name, custom_error=True)
    client.app.config.update(settings)
    client.set_cookie('other', 'keep')
    other = client.cookies['other']
    root = scheme + '://localhost/sub/'
    first = client.get(root + 'form')
    reused = client.get(root + 'form')
    assert first.text == reused.text
    updated = client.post(root + 'submit', {name: first.text})
    assert updated.text != first.text
    for res in (first, reused, updated):
        assert_cookie_options(res, name, path, *flags)
    res = client.post(root + 'submit', {name: first.text}, status=403)
    assert res.text.startswith('Custom: ')
    assert_cookie_options(res, name, path, *flags, deleted=True)
    assert client.cookies == {'other': other}


def test_secure_cookie_over_http():
    client = csrf_client()
    client.app.config['csrf.secure'] = True
    res = client.get('/sub/form')
    assert_cookie_options(res, CSRF_TOKEN, '/', True, False, '')
    rejected = client.post('/sub/submit', {CSRF_TOKEN: res.text}, status=403)
    assert 'Set-Cookie' not in rejected.headers


def test_secure_cookie_invalid_signature():
    client = csrf_client()
    client.app.config.update({'csrf.secure': True, 'csrf.httponly': True,
                              'csrf.samesite': 'Lax'})
    root = 'https://localhost/sub/'
    token = client.get(root + 'form').text
    cookie = next(iter(client.cookiejar))
    cookie.value = cookie.value.replace('!', '!X', 1)
    res = client.post(root + 'submit', {CSRF_TOKEN: token}, status=403)
    assert 'Set-Cookie' not in res.headers
    renewed = client.get(root + 'form')
    assert renewed.text != token
    assert_cookie_options(renewed, CSRF_TOKEN, '/', True, True, 'lax')


def test_cookie_options_from_ini():
    client = csrf_client()
    with TemporaryDirectory() as directory:
        ini = Path(directory) / 'csrf.ini'
        ini.write_text('[csrf]\nsecure = yes\nhttponly = false\nsamesite = None\n',
                       encoding='utf-8')
        client.app.config.load_config(str(ini))
    res = client.get('https://localhost/sub/form')
    assert_cookie_options(res, CSRF_TOKEN, '/', True, False, 'none')


@pytest.mark.parametrize('first', ['secure', 'httponly'])
def test_cookie_error_order(first):
    client = csrf_client()
    client.app.config.update({
        'catchall': False,
        'csrf.secure': 'bad' if first == 'secure' else False,
        'csrf.httponly': 'bad',
        'csrf.samesite': 'bad',
    })
    # A missing cookie causes a 403 without writing or deleting a cookie.
    client.post('/sub/submit', status=403)
    with pytest.raises(ValueError) as error:
        client.get('/sub/form')
    assert str(error.value) == f'csrf.{first} must be a boolean'
