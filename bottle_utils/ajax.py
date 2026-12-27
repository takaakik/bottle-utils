import functools
from collections.abc import MutableMapping as DictMixin

from bottle import HTTPResponse as _HTTPResponse, request, abort, template, response

from bottle_utils.common import to_bytes


def ajax_only(func):
    """Call the handler only when Bottle reports ``request.is_xhr``.

    Otherwise abort with HTTP 400. Clients can set ``X-Requested-With``
    themselves. This check provides neither authentication nor authorization.
    """
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not request.is_xhr:
            abort(400)
        return func(*args, **kwargs)
    return wrapper


def roca_view(full, partial, **defaults):
    """Render ``partial`` for XHR requests and ``full`` otherwise.

    Use ``template_func`` (default ``bottle.template``) as the renderer.
    A returned ``dict`` or other ``MutableMapping`` overrides the remaining
    defaults and the merged mapping is passed as keyword arguments. For ``None`` the renderer
    receives the defaults as its second positional argument. Other results
    pass through without rendering.

    For XHR, replace Cache-Control with ``no-store`` even on returned or
    raised ``HTTPResponse`` and ``HTTPError`` objects, including redirects.
    Later response replacements and header changes are outside this decorator.
    """
    templ = defaults.pop('template_func', template)
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            xhr = request.is_xhr
            tpl_name = partial if xhr else full
            if xhr:
                response.headers['Cache-Control'] = 'no-store'
            try:
                result = func(*args, **kwargs)
                if isinstance(result, (dict, DictMixin)):
                    tplvars = defaults.copy()
                    tplvars.update(result)
                    result = templ(tpl_name, **tplvars)
                elif result is None:
                    result = templ(tpl_name, defaults)
            except _HTTPResponse as exc:
                if xhr:
                    exc.headers['Cache-Control'] = 'no-store'
                raise
            if xhr:
                target = result if isinstance(result, _HTTPResponse) else response
                target.headers['Cache-Control'] = 'no-store'
            return result
        return wrapper
    return decorator
