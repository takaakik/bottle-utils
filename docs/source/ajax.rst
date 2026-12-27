AJAX (``bottle_utils.ajax``)
============================

The ``bottle_utils.ajax`` module provides decorators for working with AJAX
requests.

Caching partial responses
-------------------------

A cached fragment can appear in place of a full page during history
navigation. For XHR requests, ``roca_view`` replaces the response's cache
policy with ``no-store``. Ordinary requests keep their existing policy.

When combining decorators, put ``roca_view`` outside ``no_cache`` to keep
``no-store`` for XHR and ``private, no-cache`` for ordinary requests::

    @app.get('/page')
    @roca_view('page', 'fragment')
    @no_cache
    def page():
        return dict()

Reversing these decorators gives ``no_cache`` the last word. An error handler
that replaces the response or middleware that rewrites headers must set
the appropriate policy itself.

Decorators
----------

.. automodule:: bottle_utils.ajax
   :members:
