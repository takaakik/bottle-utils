"""
test_flash.py: Unit tests for ``bottle_utils.flash`` module

Bottle Utils
2014 Outernet Inc <hello@outernet.is>
All rights reserved

Licensed under BSD license. See ``LICENSE`` file in the source directory.
"""

from inspect import signature

import bottle
import pytest
from webtest import TestApp

from bottle_utils import flash
from bottle_utils.lazy import Lazy


@pytest.fixture
def app():
    app = bottle.Bottle()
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
def client(app):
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
    '', 'first\nsecond', 'a\tb', '<tag>&"\'', 'e\u0301',
])
def test_message_round_trip(client, message):
    save(client, message)
    assert flash.MESSAGE_KEY in client.cookies
    assert client.get('/sub/read').text == message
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
