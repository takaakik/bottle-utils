"""
test_csrf.py: Unit tests for ``bottle_utils.csrf`` module

Bottle Utils
2014 Outernet Inc <hello@outernet.is>
All rights reserved

Licensed under BSD license. See ``LICENSE`` file in the source directory.
"""

import hmac
import re
from http.cookies import SimpleCookie
from unittest import mock

import bottle
import pytest
from webtest import TestApp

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

from csrf_app import test_app


def test_csrf_token():
    res = test_app.get('/csrf_token')
    assert '_csrf_token' in test_app.cookies
    token = test_app.cookies['_csrf_token']
    assert 'Path=/' in res.headers['Set-Cookie'].split('; ')
    res = res.form.submit()
    assert res.status == '200 OK'
    assert res.text == 'success'
    # New token is set
    assert test_app.cookies['_csrf_token'] != token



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
def test_signed_legacy_cookie(reuse_on_get, stored_type):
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

    client.get('/legacy')
    assert client.get('/type').text == stored_type
    if reuse_on_get:
        assert client.get('/sub/form').text == token
        assert client.get('/type').text == 'str'
    assert client.post('/sub/submit', {CSRF_TOKEN: token}).text != token
    assert client.get('/type').text == 'str'


@pytest.mark.parametrize('secret', [
    None, '', b'', ' ', '\t\n', '　', b' \t', 0, 1, -1, 1.5, False, True,
    [], {}, bytearray(b'private'), 'private\ud800',
])
@mock.patch(MOD + 'request')
def test_invalid_secret(request, secret):
    request.app.config = {'csrf.secret': secret}
    with pytest.raises(ValueError) as exc:
        get_conf()
    assert str(exc.value) in (
        'csrf.secret must be a non-blank str or bytes',
        'csrf.secret must be UTF-8 encodable',
    )


@pytest.mark.parametrize('secret', [
    'x', b'x', '日本語', b'\xff\x00', ' key ', b' key ',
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
