import bottle
import pytest


@pytest.fixture
def bottle_context(monkeypatch):
    """Isolate tests that bind Bottle's thread-local request and response."""
    environ = bottle.request.environ
    response = bottle.response.copy(cls=bottle.HTTPResponse)
    response.body = bottle.response.body
    monkeypatch.setattr(bottle, 'TEMPLATES', {})
    try:
        bottle.request.bind({})
        bottle.response.bind()
        yield bottle.request
    finally:
        bottle.request.bind(environ)
        response.apply(bottle.response)
