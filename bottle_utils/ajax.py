import functools
from collections.abc import MutableMapping as DictMixin

from bottle import HTTPResponse as _HTTPResponse, request, abort, template, response

from bottle_utils.common import to_bytes


def ajax_only(func):
    """
    Return HTTP 400 response for all non-XHR requests.

    .. warning::
        AJAX header ('X-Requested-With') can be faked, so don't use this
        decorator as a security measure of any kind.

    Example::

        @ajax_only
        def hidden_from_non_xhr():
            return "Foo!"

    """
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not request.is_xhr:
            abort(400)
        return func(*args, **kwargs)
    return wrapper


def roca_view(full, partial, **defaults):
    """
    Render ``partial`` for XHR requests and ``full`` template otherwise. If
    ``template_func`` keyword argument is found, it is assumed to be a function
    that renders the template, and is used instead of the default one, which is
    ``bottle.template()``.

    .. note::
        To work around issues with Chrome browser (all platforms) when using
        this decorator in conjunction with HTML5 pushState, the decorator
        sets ``Cache-Control: no-store`` on XHR responses. This replaces any
        policy set by the handler or renderer, including on returned or raised
        ``HTTPResponse`` and ``HTTPError`` objects. Later response replacements
        or header changes are outside the decorator's control.

    Example::

        @roca_view('page.html', 'fragment.html')
        def my_roca_handler():
            return dict()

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
