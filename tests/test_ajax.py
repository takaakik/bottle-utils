"""
test_ajax.py: Unit tests for ``bottle_utils.ajax`` module

Bottle Utils
2014-2015 Outernet Inc <hello@outernet.is>
All rights reserved

Licensed under BSD license. See ``LICENSE`` file in the source directory.
"""

from collections import UserDict
from collections.abc import MutableMapping
from http.cookiejar import CookieJar
from types import MappingProxyType
from unittest import mock

import bottle
import pytest
from webtest import TestApp

import bottle_utils.ajax as mod
from bottle_utils.http import no_cache


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(bottle, 'TEMPLATES', {})
    app = bottle.Bottle()

    @app.get('/ajax_only')
    @mod.ajax_only
    def ajax_only_handler():
        return 'success'

    environ = bottle.request.environ
    response = bottle.response.copy(cls=bottle.HTTPResponse)
    response.body = bottle.response.body
    try:
        yield TestApp(app, cookiejar=CookieJar())
    finally:
        bottle.request.bind(environ)
        response.apply(bottle.response)


@pytest.mark.parametrize('headers', [{}, {'X-Requested-With': 'fetch'}])
def test_normal_request_returns_400(client, headers):
    res = client.get('/ajax_only', headers=headers, status=400)
    assert res.status_int == 400
    assert '400' in res.text
    assert 'success' not in res.text


def test_ajax_request_does_work(client):
    res = client.get('/ajax_only', xhr=True)
    assert res.status == '200 OK'
    assert res.ubody == 'success'


def test_ajax_only_aborts_non_ajax(client):
    handler = mock.create_autospec(lambda: None, return_value='ok')
    client.app.get('/guarded')(mod.ajax_only(handler))
    with mock.patch.object(mod, 'abort', wraps=bottle.abort) as abort:
        assert client.get('/guarded', xhr=True).text == 'ok'
        abort.assert_not_called()
        client.get('/guarded', status=400)
        abort.assert_called_once_with(400)
    handler.assert_called_once_with()


@mock.patch.object(mod, 'template', autospec=True)
def test_roca_view_mapping_results(template, monkeypatch):
    assert mod.DictMixin is MutableMapping
    monkeypatch.setattr(mod, 'request', bottle.BaseRequest())
    view = mod.roca_view('full', 'partial', title='default', page=1)
    data = UserDict(title='custom')
    view(lambda: data)()
    template.assert_called_once_with('full', title='custom', page=1)
    assert data == {'title': 'custom'}
    readonly = MappingProxyType(data)
    assert view(lambda: readonly)() is readonly


@pytest.mark.parametrize('headers, selected', [
    ({}, 'foo'),
    ({'X-Requested-With': 'XMLHttpRequest'}, 'bar'),
    ({'X-Requested-With': 'xmlhttprequest'}, 'bar'),
    ({'X-Requested-With': 'fetch'}, 'foo'),
])
@mock.patch.object(mod, 'template', autospec=True)
def test_roca_template_selection(template, client, headers, selected):
    template.side_effect = lambda name: name

    @client.app.get('/view')
    @mod.roca_view('foo', 'bar')
    def view():
        return {}

    res = client.get('/view', headers=headers, status=200)
    template.assert_called_once_with(selected)
    assert res.text == selected
    if selected == 'bar':
        assert res.headers['Cache-Control'] == 'no-store'
    else:
        assert 'Cache-Control' not in res.headers


@pytest.mark.parametrize('data', [{}, {'bar': 'baz'}, {'foo': 'override'}])
@mock.patch.object(mod, 'template', autospec=True)
def test_roca_defaults(template, client, data):
    template.return_value = 'rendered'

    @client.app.get('/defaults')
    @mod.roca_view('foo', 'bar', foo='bar')
    def view():
        return data

    assert client.get('/defaults').text == 'rendered'
    template.assert_called_once_with('foo', **{'foo': 'bar', **data})


@mock.patch.object(mod, 'template', autospec=True)
def test_roca_custom_template_func(template, client):
    render = mock.create_autospec(bottle.template, side_effect=bottle.template)
    full = 'Full: {{title}}'
    partial = 'Partial: {{title}}'

    @client.app.get('/custom')
    @mod.roca_view(full, partial, template_func=render, title='default')
    def view():
        return {'title': 'A & B'}

    res = client.get('/custom', xhr=True)
    assert res.text == 'Partial: A &amp; B'
    assert res.headers['Cache-Control'] == 'no-store'
    render.assert_called_once_with(partial, title='A & B')
    template.assert_not_called()


@pytest.mark.parametrize('xhr', [False, True])
@pytest.mark.parametrize('kind, status', [
    ('text', 200), ('template', 200), ('return', 201), ('raise', 201),
    ('error', 409), ('redirect', 303),
])
def test_roca_cache_policy(client, xhr, kind, status):
    policy = 'public, max-age=60'

    @client.app.get('/view')
    @mod.roca_view('Full {{title}}', 'Partial {{title}}', title='A & B')
    def view():
        if kind == 'error':
            target = bottle.HTTPError(409, 'Conflict detected')
        elif kind in ('return', 'raise'):
            target = bottle.HTTPResponse('created', status=201)
        else:
            target = bottle.response
        target.set_header('Cache-Control', policy)
        target.set_header('X-View', 'kept')
        target.set_cookie('view', 'saved', path='/')
        if kind == 'text':
            return 'plain'
        if kind == 'template':
            return None
        if kind == 'redirect':
            bottle.redirect('/next?q=1', code=303)
        if kind == 'return':
            return target
        raise target

    result = client.get('/view', xhr=xhr, status=status)
    assert result.headers['X-View'] == 'kept'
    assert client.cookies['view'] == 'saved'
    if kind == 'error':
        assert 'Conflict detected' in result.text
    elif kind == 'redirect':
        assert result.location.endswith('/next?q=1')
        assert result.body == b''
    elif kind == 'template':
        assert result.text == ('Partial' if xhr else 'Full') + ' A &amp; B'
    else:
        assert result.text == ('plain' if kind == 'text' else 'created')
    assert result.headers.getall('Cache-Control') == ['no-store' if xhr else policy]


@pytest.mark.parametrize('raised', [False, True])
def test_roca_template_response(client, raised):
    target = bottle.HTTPResponse('rendered', status=202)

    def render(name, **values):
        if raised:
            raise target
        return target

    @client.app.get('/render')
    @mod.roca_view('full', 'partial', template_func=render)
    def view():
        return {}

    result = client.get('/render', xhr=True, status=202)
    assert result.text == 'rendered'
    assert result.headers['Cache-Control'] == 'no-store'


@pytest.mark.parametrize('outer_roca', [True, False])
def test_roca_no_cache_order(client, outer_roca):
    view = mod.roca_view('full', 'partial')

    def handler():
        return bottle.HTTPResponse('ok')

    wrapped = view(no_cache(handler)) if outer_roca else no_cache(view(handler))
    client.app.get('/order')(wrapped)
    assert client.get('/order').headers['Cache-Control'] == 'private, no-cache'
    expected = 'no-store' if outer_roca else 'private, no-cache'
    assert client.get('/order', xhr=True).headers['Cache-Control'] == expected


def test_roca_replacement_error_response(client):
    error = bottle.HTTPError(403, 'denied')

    @client.app.error(403)
    def replace(exc):
        assert exc is error
        return bottle.HTTPResponse('replacement', status=403,
                                   headers={'Cache-Control': 'private'})

    @client.app.get('/denied')
    @mod.roca_view('full', 'partial')
    def denied():
        raise error

    result = client.get('/denied', xhr=True, status=403)
    assert result.text == 'replacement'
    assert result.headers['Cache-Control'] == 'private'
    assert error.headers['Cache-Control'] == 'no-store'
