import bottle
from webtest import TestApp

from bottle_utils.http import no_cache


def test_no_cache():
    app = bottle.Bottle()
    app.config['catchall'] = False

    @app.get('/')
    @no_cache
    def index():
        return 'OK'

    response = TestApp(app).get('/', status=200)
    assert response.text == 'OK'
    assert response.headers['Cache-Control'] == 'private, no-cache'
