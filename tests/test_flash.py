"""
test_flash.py: Unit tests for ``bottle_utils.flash`` module

Bottle Utils
2014 Outernet Inc <hello@outernet.is>
All rights reserved

Licensed under BSD license. See ``LICENSE`` file in the source directory.
"""

import base64
import hmac
import pickle
from http.cookies import SimpleCookie
from inspect import signature
from unittest.mock import patch

import bottle
import pytest
from webtest import TestApp

from bottle_utils import csrf, flash
from bottle_utils.lazy import Lazy


@pytest.fixture
def app():
    app = bottle.Bottle()
    app.config['flash.secret'] = 'test-key'
    app.install(flash.message_plugin)

    @app.post('/sub/set')
    def send():
        bottle.response.flash(bottle.request.json['message'])

    @app.get('/sub/read')
    def read():
        return str(bottle.request.message)

    @app.get('/sub/skip')
    def skip():
        return 'unused'

    return app


@pytest.fixture
def client(app, bottle_context):
    return TestApp(app)


def save(client, message='Hello'):
    return client.post_json('/sub/set', {'message': message})


def test_public_signatures():
    assert str(signature(flash.get_message)) == '()'
    assert str(signature(flash.set_message)) == '(msg)'
    assert str(signature(flash.message_plugin)) == '(func)'


def test_getting_empty_message(client):
    assert client.get('/sub/read').text == ''


@pytest.mark.parametrize('message', [
    'Hello', 'こんにちは', '안녕하세요', '你好', 'café', '🙂🚀',
    '', 'first\nsecond', 'a\tb', '<tag>&"\'', 'e\u0301', '\u00e9',
    'a\0b', 'a\x01\x1fb', 'a\rb', 'a\r\nb', 'a\x7fb',
])
def test_message_round_trip(client, message):
    saved = save(client, message)
    assert flash.MESSAGE_KEY in client.cookies
    read = client.get('/sub/read')
    for header in (saved.headers['Set-Cookie'], read.request.headers['Cookie']):
        assert all(32 <= ord(char) < 127 for char in header)
    assert read.text == message
    assert flash.MESSAGE_KEY not in client.cookies
    assert client.get('/sub/read').text == ''


def test_unevaluated_message_survives(client):
    save(client)
    result = client.get('/sub/skip')
    assert 'Set-Cookie' not in result.headers
    assert client.get('/sub/read').text == 'Hello'


def test_request_attribute_access_consumes_cookie(app, client):
    # Current limitation: Bottle probes __get__ on lookup, evaluating Lazy
    # even when the handler never renders the message.
    @app.get('/sub/access')
    def access():
        message = bottle.request.message
        assert isinstance(message, Lazy)
        return 'unused'

    save(client)
    client.get('/sub/access')
    assert flash.MESSAGE_KEY not in client.cookies


def test_lazy_evaluation(app, client):
    @app.get('/sub/lazy')
    def lazy():
        message = flash.get_message()
        assert isinstance(message, Lazy)
        return 'unused'

    save(client)
    assert 'Set-Cookie' not in client.get('/sub/lazy').headers
    assert client.get('/sub/read').text == 'Hello'


def test_repeated_evaluation(app, client):
    # Deletion affects future requests. It does not consume the in-memory text.
    @app.get('/sub/twice')
    def twice():
        message = bottle.request.message
        return str(message) + '|' + str(message)

    save(client)
    assert client.get('/sub/twice').text == 'Hello|Hello'
    assert flash.MESSAGE_KEY not in client.cookies


def test_overwrite_message(app, client):
    @app.post('/sub/replace')
    def replace():
        assert bottle.request._message == 'old'
        bottle.response.flash('first')
        assert bottle.request._message == 'first'
        bottle.response.flash('last')
        assert bottle.request._message == 'last'

    save(client, 'old')
    client.post('/sub/replace')
    assert client.get('/sub/read').text == 'last'


@pytest.mark.parametrize('path', ['/', '/sub'])
def test_cookie_scope(app, client, monkeypatch, path):
    monkeypatch.setattr(flash, 'ROOT', path)

    @app.get('/outside')
    def outside():
        return 'yes' if flash.MESSAGE_KEY in bottle.request.cookies else 'no'

    @app.get('/unrelated')
    def unrelated():
        bottle.response.set_cookie('other', 'keep', path='/')

    client.get('/unrelated')
    result = save(client)
    assert 'Path=' + path in result.headers['Set-Cookie'].split('; ')
    assert client.get('/outside').text == ('yes' if path == '/' else 'no')
    result = client.get('/sub/read')
    assert result.text == 'Hello'
    assert 'Path=' + path in result.headers['Set-Cookie'].split('; ')
    assert client.cookies == {'other': 'keep'}


@pytest.mark.parametrize('operation', ['save', 'delete'])
def test_redirect_preserves_cookie_changes(app, client, operation):
    @app.post('/sub/redirect')
    def redirect():
        if operation == 'save':
            bottle.response.flash('Hello')
        else:
            assert str(bottle.request.message) == 'Hello'
        bottle.redirect('/sub/read')

    if operation == 'delete':
        save(client)
    result = client.post('/sub/redirect', status=(302, 303))
    assert 'Set-Cookie' in result.headers
    assert (flash.MESSAGE_KEY in client.cookies) == (operation == 'save')
    assert result.follow().text == ('Hello' if operation == 'save' else '')


@pytest.mark.parametrize('operation', ['save', 'delete'])
@pytest.mark.parametrize('kind, status', [('independent', 200), ('abort', 400)])
def test_replaced_response_loses_cookie_changes(app, client, operation, kind, status):
    # Document a current limitation. Revisit if response handling changes.
    @app.post('/sub/replace')
    def replace():
        if operation == 'save':
            bottle.response.flash('Hello')
        else:
            assert str(bottle.request.message) == 'Hello'
        if kind == 'abort':
            bottle.abort(400)
        return bottle.HTTPResponse('OK')

    if operation == 'delete':
        save(client)
    result = client.post('/sub/replace', status=status)
    assert 'Set-Cookie' not in result.headers
    assert client.get('/sub/read').text == ('Hello' if operation == 'delete' else '')


def test_template_escapes_message(app, client):
    @app.get('/sub/html')
    def render():
        return bottle.SimpleTemplate('<p>{{ message }}</p>').render(
            message=bottle.request.message)

    save(client, '<b>café & 日本</b>')
    assert client.get('/sub/html').text == '<p>&lt;b&gt;café &amp; 日本&lt;/b&gt;</p>'
    assert flash.MESSAGE_KEY not in client.cookies


def signed_value(payload, key=b'test-key'):
    data = b'bottle_utils.flash\0v1\0_flash\0' + payload.encode('ascii')
    digest = hmac.digest(key, data, 'sha256')
    tag = base64.urlsafe_b64encode(digest).rstrip(b'=').decode('ascii')
    return f'v1.{payload}.{tag}'


@pytest.mark.parametrize('key', ['a', ' 日本 ', b' key ', b'\xff', b'\xc2\xa0'])
def test_signed_format(app, client, key):
    app.config['flash.secret'] = key
    save(client, 'Hello')
    raw = key.encode() if isinstance(key, str) else key
    assert client.cookies[flash.MESSAGE_KEY] == signed_value('SGVsbG8', raw)
    with patch('hmac.compare_digest', wraps=hmac.compare_digest) as compare:
        assert client.get('/sub/read').text == 'Hello'
        compare.assert_called_once()


def test_missing_secret(app, client):
    del app.config['flash.secret']
    app.config['catchall'] = False
    with pytest.raises(KeyError, match='flash.secret'):
        client.get('/sub/skip')


@pytest.mark.parametrize('key', [
    None, '', b'', ' \t', b'\n ', 0, 1, True, [], {}, bytearray(b'key'),
    'sensitive\ud800', '\u00a0',
])
def test_invalid_secret(app, client, key):
    app.config['flash.secret'] = key
    app.config['catchall'] = False
    with pytest.raises(ValueError, match='flash.secret') as error:
        client.get('/sub/skip')
    reason = 'UTF-8 encodable' if key == 'sensitive\ud800' else 'a non-blank str or bytes'
    assert str(error.value) == f'flash.secret must be {reason}'


def test_secret_error_precedes_invalid_path(app, client):
    app.config.update({'catchall': False, 'flash.secret': None, 'flash.path': ''})
    with pytest.raises(ValueError, match='flash.secret'):
        save(client)


def test_bytes_secret_is_not_copied(app, client):
    key = b' key '
    app.config['flash.secret'] = key

    @app.get('/key')
    def check():
        assert flash._get_secret() is key

    client.get('/key')


def test_no_cookie_needs_no_cleanup(client):
    assert 'Set-Cookie' not in client.get('/sub/skip').headers


def test_rotated_key(app, client):
    save(client)
    app.config['flash.secret'] = 'another-key'
    assert client.get('/sub/read').text == ''
    assert flash.MESSAGE_KEY not in client.cookies


@pytest.mark.parametrize('value', [
    '', 'invalid', '!dummy?legacy', 'v1.only', 'v1.a.b.c',
    signed_value('QQ').replace('v1.', 'v2.'),
    signed_value('QQ').replace('.QQ.', '.Qg.'),
    signed_value('QQ')[:-1] + '!',
    signed_value('QQ')[:-1], signed_value('QQ') + 'A',
    signed_value('A'), signed_value('QQ=='), signed_value('QR'),
    signed_value('Q!'), signed_value('4L+A'), signed_value('4L/A'),
    signed_value('_w'),
    signed_value('A' * 3748),
])
def test_invalid_cookie(app, client, value):
    @app.get('/inspect')
    def inspect_message():
        # Check cleanup without triggering Lazy's normal deletion.
        return bottle.request._message

    # Match the host-only domain used by the response cookie.
    client.extra_environ['HTTP_HOST'] = 'localhost'
    client.set_cookie(flash.MESSAGE_KEY, value)
    assert flash.MESSAGE_KEY in client.cookies
    with patch.object(pickle, 'loads', side_effect=AssertionError):
        result = client.get('/inspect')
    assert result.text == ''
    assert 'Max-Age=-1' in result.headers['Set-Cookie']
    assert flash.MESSAGE_KEY not in client.cookies


def test_no_pickle(client):
    with patch.object(pickle, 'loads', side_effect=AssertionError), \
            patch.object(pickle, 'dumps', side_effect=AssertionError):
        save(client)
        assert client.get('/sub/read').text == 'Hello'
    assert not hasattr(flash, 'SECRET')


@pytest.mark.parametrize('message', [
    'a' * 2809, 'a' * 2810, '日' * 936, '日' * 936 + 'aa',
    '🙂' * 702, '🙂' * 702 + 'aa', 'a日🙂' * 351 + 'ab',
], ids=['ascii-below', 'ascii-max', 'ja-below', 'ja-max',
        'emoji-below', 'emoji-max', 'mixed-max'])
def test_maximum_size(client, message):
    save(client, message)
    payload = base64.urlsafe_b64encode(message.encode()).rstrip(b'=').decode()
    assert client.cookies[flash.MESSAGE_KEY] == signed_value(payload)
    assert client.get('/sub/read').text == message


def test_custom_cookie_size(client, monkeypatch):
    # Four additional name characters leave room for three fewer bytes.
    monkeypatch.setattr(flash, 'MESSAGE_KEY', '_flash_msg')
    save(client, 'a' * 2807)
    assert client.get('/sub/read').text == 'a' * 2807


def test_string_subclass(app, client):
    class Text(str):
        pass

    @app.post('/text')
    def send():
        bottle.response.flash(Text('日本🙂'))

    client.post('/text')
    assert client.get('/sub/read').text == '日本🙂'


@pytest.mark.parametrize('char, count, key', [
    ('a', 2811, '_flash'), ('日', 937, '_flash'), ('🙂', 703, '_flash'),
    ('a', 1_000_000, '_flash'), ('日', 1_000_000, '_flash'),
    ('a', 2808, '_flash_msg'),
])
def test_oversize_before_encoding(app, client, monkeypatch, char, count, key):
    monkeypatch.setattr(flash, 'MESSAGE_KEY', key)

    class OversizedText(str):
        def encode(self, *args, **kwargs):
            if count > 2810:
                pytest.fail('Oversized character count reached UTF-8 encoding')
            return super().encode(*args, **kwargs)

    message = OversizedText(char * count)

    @app.post('/replace')
    def replace():
        with (patch.object(flash, '_encode', wraps=flash._encode) as encode,
              patch('hmac.digest', wraps=hmac.digest) as digest):
            with pytest.raises(ValueError, match='^Flash message does not fit into a cookie$'):
                bottle.response.flash(message)
            encode.assert_not_called()
            digest.assert_not_called()
        assert bottle.request._message == 'keep'

    save(client, 'keep')
    previous = client.cookies[key]
    assert 'Set-Cookie' not in client.post('/replace').headers
    assert client.cookies[key] == previous
    assert client.get('/sub/read').text == 'keep'


@pytest.mark.parametrize('bad, error', [
    (b'bytes', TypeError), (None, TypeError), (12, TypeError),
    ('a' * 2811, ValueError), ('日' * 937, ValueError), ('\ud800', ValueError),
    ('a' * 2810 + '\ud800', ValueError),
], ids=['bytes', 'none', 'integer', 'oversize', 'unicode-size', 'surrogate',
        'oversize-surrogate'])
def test_failed_save_preserves_message(app, client, bad, error):
    @app.post('/replace')
    def replace():
        bottle.response.flash('keep')
        with pytest.raises(error) as exc:
            bottle.response.flash(bad)
        if bad == '\ud800':
            assert str(exc.value) == 'Flash message must be UTF-8 encodable'
        elif error is ValueError:
            assert str(exc.value) == 'Flash message does not fit into a cookie'
        assert bottle.request._message == 'keep'

    client.post('/replace')
    assert client.get('/sub/read').text == 'keep'


def assert_attributes(result, path='/', secure=False, httponly=True,
                      samesite='lax', deleted=False):
    cookie = SimpleCookie(result.headers['Set-Cookie'])[flash.MESSAGE_KEY]
    assert cookie['path'] == path
    assert bool(cookie['secure']) is secure
    assert bool(cookie['httponly']) is httponly
    assert cookie['samesite'].lower() == samesite
    assert cookie['max-age'] == ('-1' if deleted else '')
    assert bool(cookie['expires']) is deleted


@pytest.mark.parametrize('settings, flags', [
    ({}, (False, True, 'lax')),
    ({'flash.secure': False, 'flash.httponly': False, 'flash.samesite': None},
     (False, False, '')),
    ({'flash.secure': True, 'flash.httponly': True, 'flash.samesite': ' LAX '},
     (True, True, 'lax')),
    ({'flash.secure': 'yes', 'flash.samesite': ' nOnE '}, (True, True, 'none')),
    ({'flash.httponly': 'off', 'flash.samesite': 'STRICT'}, (False, False, 'strict')),
])
@pytest.mark.parametrize('path', ['/', '/sub'])
def test_cookie_attributes(app, client, settings, flags, path):
    app.config.update(settings)
    app.config['flash.path'] = path
    client.extra_environ['wsgi.url_scheme'] = 'https'
    assert_attributes(save(client), path, *flags)
    assert 'Set-Cookie' not in client.get('/sub/skip').headers
    result = client.get('/sub/read')
    assert result.text == 'Hello'
    assert_attributes(result, path, *flags, deleted=True)
    assert not client.cookies

    save(client)
    next(iter(client.cookiejar)).value = 'invalid'
    result = client.get('/sub/skip')
    assert_attributes(result, path, *flags, deleted=True)
    assert not client.cookies


@pytest.mark.parametrize('value, expected', [
    (' TRUE ', True), ('Yes', True), (' on ', True), (' 1 ', True),
    (' False ', False), ('NO', False), (' Off ', False), (' 0 ', False),
])
def test_boolean_options(app, client, value, expected):
    app.config.update({'flash.secure': value, 'flash.httponly': value})
    assert_attributes(save(client), secure=expected, httponly=expected)


@pytest.mark.parametrize('key', ['flash.secure', 'flash.httponly'])
@pytest.mark.parametrize('value', [None, 0, 1, '', 'maybe', b'on', []])
def test_invalid_boolean(app, client, key, value):
    app.config['catchall'] = False
    app.config[key] = value
    with pytest.raises(ValueError, match=key):
        save(client)


@pytest.mark.parametrize('value', ['', 'other', False, 1, b'Lax', 'None', ' NONE '])
def test_invalid_samesite(app, client, value):
    app.config['catchall'] = False
    app.config['flash.samesite'] = value
    with pytest.raises(ValueError, match='flash.samesite'):
        save(client)


@pytest.mark.parametrize('value', [
    None, b'/', 1, False, '', 'relative', ' /sub', '/sub ', '/a;b',
    '/a\r\nb', '/a\x7f', '/日本', '/a?b', '/a#b', '/a\\b',
])
def test_invalid_path(app, client, value):
    app.config['catchall'] = False
    app.config['flash.path'] = value
    with pytest.raises(ValueError, match='flash.path'):
        save(client)


def test_flash_ini(app, client, tmp_path):
    ini = tmp_path / 'flash.ini'
    ini.write_text('[flash]\nsecure = YES\nhttponly = off\nsamesite = None\n'
                   'path = /sub\n', encoding='utf-8')
    app.config.load_config(str(ini))
    assert_attributes(save(client), '/sub', True, False, 'none')


def test_secure_transport_and_path(app, client):
    app.config.update({'flash.secure': True, 'flash.path': '/sub'})

    @app.get('/outside')
    def outside():
        assert flash.MESSAGE_KEY not in bottle.request.cookies

    @app.get('/sub/check')
    def check():
        assert flash.MESSAGE_KEY not in bottle.request.cookies

    root = 'https://localhost'
    result = client.post_json(root + '/sub/set', {'message': 'private'})
    assert_attributes(result, '/sub', True)
    client.get('http://localhost/sub/check')
    client.get(root + '/outside')
    assert client.get(root + '/sub/read').text == 'private'


def test_redirect_attributes(app, client):
    app.config.update({'flash.secure': True, 'flash.path': '/sub',
                       'flash.samesite': 'Strict'})

    @app.post('/sub/start')
    def start():
        bottle.response.flash('redirected')
        bottle.redirect('/sub/consume')

    @app.get('/sub/consume')
    def consume():
        assert str(bottle.request.message) == 'redirected'
        bottle.redirect('/sub/skip')

    result = client.post('https://localhost/sub/start')
    assert_attributes(result, '/sub', True, True, 'strict')
    result = result.follow()
    assert_attributes(result, '/sub', True, True, 'strict', deleted=True)
    assert not client.cookies


@pytest.mark.parametrize('operations, expected', [
    ('read save', 'new'),
    ('read save replace', 'last'),
    ('read read save', 'new'),
    ('save read replace', 'last'),
    ('read save redirect', 'new'),
    ('read save read', ''),
    ('read fail', ''),
    ('read save fail', 'new'),
])
def test_last_flash_operation(app, client, operations, expected):
    app.config.update({'flash.path': '/sub', 'flash.secure': True,
                       'flash.httponly': True, 'flash.samesite': 'Strict'})
    client.extra_environ['wsgi.url_scheme'] = 'https'

    @app.post('/sub/change')
    def change():
        current = 'old'
        for operation in operations.split():
            if operation == 'read':
                assert str(bottle.request.message) == current
            elif operation == 'fail':
                with pytest.raises(TypeError):
                    bottle.response.flash(None)
                assert bottle.request._message == current
            elif operation == 'redirect':
                bottle.redirect('/sub/read')
            else:
                current = {'save': 'new', 'replace': 'last'}[operation]
                bottle.response.flash(current)

    client.set_cookie('other', 'keep')
    other = client.cookies['other']
    assert_attributes(save(client, 'old'), '/sub', True, True, 'strict')
    result = client.post('/sub/change')
    assert_attributes(result, '/sub', True, True, 'strict', deleted=not expected)
    assert (flash.MESSAGE_KEY in client.cookies) == bool(expected)
    if operations.endswith('redirect'):
        assert result.status_int in (302, 303)
        assert result.follow().text == expected
    else:
        assert client.get('/sub/read').text == expected
    assert client.cookies == {'other': other}


@pytest.mark.parametrize('value', ['invalid', '!dummy?legacy'])
def test_save_after_automatic_deletion(client, value):
    save(client, 'old')
    next(iter(client.cookiejar)).value = value
    result = save(client, 'new')
    assert_attributes(result)
    assert client.get('/sub/read').text == 'new'


@pytest.mark.parametrize('first', ['path', 'secure', 'httponly'])
def test_cookie_error_order(app, client, first):
    app.config.update({
        'catchall': False,
        'flash.path': '' if first == 'path' else '/',
        'flash.secure': False if first == 'httponly' else 'bad',
        'flash.httponly': 'bad',
        'flash.samesite': 'bad',
    })
    client.get('/sub/skip')
    with pytest.raises(ValueError) as error:
        save(client)
    reason = 'an absolute ASCII cookie path' if first == 'path' else 'a boolean'
    assert str(error.value) == f'flash.{first} must be {reason}'


@pytest.mark.parametrize('settings, csrf_flags, flash_flags', [
    ({}, (False, False, ''), (False, True, 'lax')),
    ({'csrf.secure': True, 'csrf.httponly': True, 'csrf.samesite': 'Strict'},
     (True, True, 'strict'), (False, True, 'lax')),
    ({'flash.secure': True, 'flash.httponly': False, 'flash.samesite': 'None'},
     (False, False, ''), (True, False, 'none')),
])
def test_cookie_settings_are_independent(app, client, settings, csrf_flags, flash_flags):
    app.config['csrf.secret'] = 'csrf-key'
    app.config.update(settings)

    @app.get('/both')
    @csrf.csrf_token
    def both():
        bottle.response.flash('saved')

    result = client.get('https://localhost/both')
    cookies = SimpleCookie()
    for header in result.headers.getall('Set-Cookie'):
        cookies.load(header)
    for name, flags in [(csrf.CSRF_TOKEN, csrf_flags), (flash.MESSAGE_KEY, flash_flags)]:
        cookie = cookies[name]
        assert (bool(cookie['secure']), bool(cookie['httponly']),
                cookie['samesite'].lower()) == flags


@pytest.mark.parametrize('target', ['Flash message', 'flash.secret', 'csrf.secret'])
@pytest.mark.parametrize('debug', [False, True])
def test_utf8_error_privacy(app, client, monkeypatch, target, debug):
    monkeypatch.setattr(bottle, 'DEBUG', debug)
    marker = 'sample-' + target.replace(' ', '-')
    invalid = marker + '\ud800'
    if target != 'Flash message':
        app.config[target] = invalid

    @app.get('/invalid')
    def invalid_input():
        if target == 'csrf.secret':
            csrf.get_conf()
        else:
            bottle.response.flash(invalid if target == 'Flash message' else 'ok')

    result = client.get('/invalid', status=500, expect_errors=True)
    assert marker not in result.text
    assert marker not in result.errors

    app.config['catchall'] = False
    with pytest.raises(ValueError) as caught:
        client.get('/invalid')
    error = caught.value
    assert type(error) is ValueError
    assert error.args == (f'{target} must be UTF-8 encodable',)
    assert marker not in str(error)
    assert marker not in repr(error)
    assert error.__context__ is None
    assert error.__cause__ is None
