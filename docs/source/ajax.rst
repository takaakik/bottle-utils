AJAX (``bottle_utils.ajax``)
============================

Bottle treats a request as XHR when ``X-Requested-With`` equals
``XMLHttpRequest`` (case-insensitive). Set this header explicitly with
``fetch()``. Any client can supply it, so authenticate and authorize
requests separately.

The same route can serve a complete page or just its contents. The
handler's mapping overrides template defaults. Returning ``None`` uses
the defaults alone. An independent response bypasses template rendering.

.. code-block:: python

    from bottle import Bottle, HTTPResponse
    from bottle_utils.ajax import ajax_only, roca_view
    from bottle_utils.http import no_cache

    app = Bottle()

    @app.get('/page')
    @roca_view('<main>{{title}}</main>', '<span>{{title}}</span>', title='Home')
    @no_cache
    def page():
        return {'title': 'News'}

    @app.get('/status')
    @ajax_only
    @roca_view('page', 'fragment')
    def status():
        return HTTPResponse('Ready', headers={'Cache-Control': 'public'})

Caching partial responses
-------------------------

A cached fragment can appear in place of a full page during history
navigation. For XHR requests, ``roca_view`` replaces the response's cache
policy with ``no-store``. Ordinary requests keep their existing policy.

When combining decorators, put ``roca_view`` outside ``no_cache`` to keep
``no-store`` for XHR and ``private, no-cache`` for ordinary requests.
Returned and raised responses, including redirects and HTTP errors,
receive the XHR policy even if they already specify Cache-Control.

Reversing these decorators gives ``no_cache`` the last word. An error handler
that replaces the response or middleware that rewrites headers must set
the appropriate policy itself.

Decorators
----------

.. automodule:: bottle_utils.ajax
   :members:
