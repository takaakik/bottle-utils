import gettext
import functools

from collections.abc import MutableMapping as DictMixin
from urllib.parse import quote_from_bytes as _quote_from_bytes
from warnings import warn

from bottle import (redirect,
                    request,
                    response,
                    template,
                    BaseTemplate)

from .lazy import lazy
from .html import quoted_url
from .common import to_unicode


_MOUNT_KEY = 'bottle_utils.i18n.mount'
CONTEXT_SEPARATOR = '\x04'


def dummy_gettext(message):
    """
    Mimic ``gettext()`` function. This is a passthrough function with the same
    signature as ``gettext()``. It can be used to simulate translation for
    applications that are untranslated, without the overhead of calling the
    real ``gettext()``.
    """
    return message


def dummy_ngettext(singular, plural, n):
    """
    Mimic ``ngettext()`` function. This is a passthrough function with the
    same signature as ``ngettext()``. It can be used to simulate translation
    for applications that are untranslated, without the overhead of calling the
    real ``ngettext()``.

    This function returns the verbatim singular message if ``n`` is 1,
    otherwise the verbatim plural message.
    """
    if n == 1:
        return singular
    return plural


def dummy_pgettext(context, message):
    """Return the original message, ignoring its translation context."""
    return dummy_gettext(message)


def dummy_npgettext(context, singular, plural, n):
    """Ignore context and return the singular for one or the plural otherwise."""
    return dummy_ngettext(singular, plural, n)


@lazy
def lazy_gettext(message):
    """Return a lazy translation of ``message`` using the current request.

    Evaluation raises ``AttributeError`` if the request has no translation API."""
    gettext = request.gettext.gettext
    return to_unicode(gettext(message))


@lazy
def lazy_ngettext(singular, plural, n):
    """Return a lazy translation using the catalog's plural rules for ``n``.

    Evaluation requires ``request.gettext``, as for :func:`lazy_gettext`."""
    ngettext = request.gettext.ngettext
    return to_unicode(ngettext(singular, plural, n))


def lazy_pgettext(context, message):
    """Prefix the message with its context and return a :func:`lazy_gettext`
    proxy. An untranslated result can still contain the context separator."""
    message = '%s%s%s' % (context, CONTEXT_SEPARATOR, message)
    return lazy_gettext(message)


def lazy_npgettext(context, singular, plural, n):
    """Prefix both forms with their context and return a :func:`lazy_ngettext`
    proxy. An untranslated result can still contain the context separator."""
    singular = '%s%s%s' % (context, CONTEXT_SEPARATOR, singular)
    plural = '%s%s%s' % (context, CONTEXT_SEPARATOR, plural)
    return lazy_ngettext(singular, plural, n)


def full_path():
    """Return Bottle's current full path including the mount and any query.

    The middleware has already removed a matched locale from the path."""
    path = request.fullpath
    qs = request.query_string
    if qs:
        return '%s?%s' % (path, qs)
    return path


@lazy
def i18n_path(path=None, locale=None):
    """Return a lazy localized path using the given locale or the request locale.

    An omitted or empty path uses :func:`full_path`. Supply explicit paths
    with a leading slash and without a locale. An existing mount prefix
    is recognized at a segment boundary. This helper does not quote the
    path or parse the query. If the selected locale is empty,
    the path is returned unchanged."""
    path = path or full_path()
    locale = locale or request.locale
    if not locale:
        # This is a bit unexpected, but it obviously can happen
        return path
    mount = request.environ.get(_MOUNT_KEY, '')
    if mount:
        if path == mount or path.startswith(mount + '?'):
            path = '/' + path[len(mount):]
        elif path.startswith(mount + '/'):
            path = path[len(mount):]
    return '{}/{}{}'.format(mount, locale, path)


@lazy
def i18n_url(route, **params):
    """Build a lazy localized URL for a named route.

    The optional ``locale`` overrides the request locale. Other parameters
    go to :func:`bottle_utils.html.quoted_url` as unquoted values.
    The result wraps the lazy :func:`i18n_path` result, so coercion with
    ``str()`` can raise ``TypeError``."""
    locale = params.pop('locale', request.locale)
    path = quoted_url(route, **params)
    return i18n_path(path, locale=locale)


def i18n_view(tpl_base_name=None, **defaults):
    """Select a template by appending the lower-case locale to the base name.

    For example, ``i18n_view('page')`` selects ``page_en_us`` for ``en_US``.
    Omit the file extension. If the locale attribute is absent, the base
    name is used. A returned dictionary or mutable mapping overrides
    template defaults. Returning ``None`` renders with defaults alone.
    Other return values pass through unchanged."""
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            try:
                locale = request.locale
                tpl_name = '%s_%s' % (tpl_base_name, locale.lower())
            except AttributeError:
                tpl_name = tpl_base_name
            tplvars = defaults.copy()
            result = func(*args, **kwargs)
            if isinstance(result, (dict, DictMixin)):
                tplvars.update(result)
                return template(tpl_name, **tplvars)
            elif result is None:
                return template(tpl_name, **tplvars)
            return result
        return wrapper
    return decorator


class I18NWarning(RuntimeWarning):
    """Warn about a missing translation catalog or skipped plugin installation."""
    pass


class I18NPlugin(object):
    """Wrap a WSGI application and install a Bottle API v2 plugin.

    Pass a Bottle instance as ``app`` and serve the resulting wrapper.
    The middleware records the locale and original path before routing.
    The plugin wraps matched routes with :meth:`apply`.

    Supply ``langs`` as a list of (locale, display name) pairs and choose
    a supported ``default_locale``. Catalogs are loaded with
    ``gettext.translation()`` from ``locale_dir/LANG/LC_MESSAGES/DOMAIN.mo``.
    The default domain is ``messages``. On an OS error, initialization emits
    :class:`I18NWarning` and uses the ``gettext`` module for that locale.

    Initialization updates ``BaseTemplate.defaults`` even with ``noplugin=True``.
    That option skips automatic installation. Use :meth:`install_plugin`
    on the underlying Bottle application when wrapping another middleware.

    See the `Bottle plugin API <https://bottlepy.org/docs/stable/plugins/dev.html#plugin-api>`_
    and `Python gettext documentation <https://docs.python.org/3/library/gettext.html>`_."""

    # Bottle plugin name
    name = 'i18n'
    # Bottle plugin API version
    api = 2

    def __init__(self, app, langs, default_locale, locale_dir,
                 domain='messages', noplugin=False):
        # The original bottle application object is accessible as ``app``
        # attribute after initialization.
        self.app = app

        # Supported languages as iterable of `(locale, native_name)` tuples.
        self.langs = langs

        # Supported locales (calculated based on ``langs`` iterable).
        self.locales = [lang[0] for lang in langs]

        # Default locale.
        self.default_locale = default_locale

        # Directory that stores ``.po`` and ``.mo`` files.
        self.locale_dir = locale_dir

        # Domain of the translation.
        self.domain = domain

        # A dictionary that maps locales to ``gettext.translation()`` objects
        # for each locale. Appropriate API object is selected from each
        self.gettext_apis = {}

        # Prepare gettext class-based APIs for consumption
        for locale in self.locales:
            try:
                api = gettext.translation(domain, locale_dir,
                                          languages=[locale])
            except OSError:
                api = gettext
                warn(I18NWarning("No MO file found for '%s' locale" % locale))
            self.gettext_apis[locale] = api

        # Provide translation methods to templates
        BaseTemplate.defaults.update({
            '_': lazy_gettext,
            'gettext': lazy_gettext,
            'ngettext': lazy_ngettext,
            'pgettext': lazy_pgettext,
            'npgettext': lazy_npgettext,
            'i18n_path': i18n_path,
            'i18n_url': i18n_url,
            'languages': langs,
        })

        if noplugin:
            return
        try:
            self.install_plugin()
        except AttributeError:
            # It's not strictly necessary to install the plugin automatically
            # like this, especially if there are other WSGI middleware in the
            # stack. We should still warn. It may be unintentional.
            warn(I18NWarning('I18NPlugin: Not a bottle app. Skipping '
                             'plugin installation.'))

    def __call__(self, e, h):
        # A downstream dispatcher may extend SCRIPT_NAME after locale matching.
        """Handle a WSGI environment ``e`` and start-response callable ``h``.

        Record the mount, ``LOCALE`` and ``ORIGINAL_PATH`` (using ``/`` for an
        empty path). Strip a matched locale from ``PATH_INFO`` and return
        the wrapped application's response iterable."""
        e[_MOUNT_KEY] = e.get('SCRIPT_NAME', '').rstrip('/')
        path = e['PATH_INFO']
        e['LOCALE'] = locale = self.match_locale(path)
        e['ORIGINAL_PATH'] = path or '/'
        if locale:
            e['PATH_INFO'] = self.strip_prefix(path, locale)
        return self.app(e, h)

    def install_plugin(self, app=None):
        """Register this instance with the specified Bottle application.

        Without an argument, use the application passed to the constructor.
        Call this once if automatic installation was disabled."""
        app = app or self.app
        app.install(self)

    def apply(self, callback, route):
        """Return a route wrapper that sets the original path and translation API.

        For localized routes, remember the URL locale in a cookie or redirect
        to the preferred locale if the prefix is missing. With ``no_i18n=True``,
        use null translations and skip automatic redirects and cookie writes."""
        try:
            ignored = route.config.get('no_i18n', False)
        except AttributeError:
            ignored = False

        def wrapper(*args, **kwargs):
            original_path = request.environ.get('ORIGINAL_PATH', request.fullpath)
            query_string = request.environ.get('QUERY_STRING')
            if query_string:
                original_path = '{0}?{1}'.format(original_path, query_string)
            request.original_path = original_path
            default_locale = request.get_cookie('locale', self.default_locale)
            if not ignored:
                request.default_locale = default_locale
                request.locale = locale = request.environ.get('LOCALE')
                if locale:
                    response.set_cookie('locale', locale, path='/')
                if locale not in self.locales:
                    mount = request.environ.get(_MOUNT_KEY)
                    if mount is None:
                        # Without the middleware, the path may already be Unicode.
                        redirect(i18n_path(request.original_path, default_locale))
                    # Recover PEP 3333 path bytes before quoting, separately
                    # from the already encoded query string.
                    path = request.environ['ORIGINAL_PATH']
                    prefix = '/' + default_locale if default_locale else ''
                    target = (_quote_from_bytes(mount.encode('latin1')) + prefix
                              + _quote_from_bytes(path.encode('latin1')))
                    if query_string:
                        target += '?' + query_string
                    redirect(target)
                else:
                    request.gettext = self.gettext_apis[locale]
            else:
                # Dummy translation is used for paths which are excepted from
                # i18n plugin.
                request.gettext = gettext.NullTranslations()
                request.locale = default_locale

            return callback(*args, **kwargs)
        return wrapper

    def match_locale(self, path):
        """Return the configured spelling of the first matching locale or ``None``.

        Compare the first path segment case-insensitively. Override this
        method to customize how the middleware identifies a locale."""
        if not path:
            return None
        path_prefix = path.split('/')[1].lower()
        for locale in self.locales:
            if path_prefix == locale.lower():
                return locale
        return None

    @staticmethod
    def strip_prefix(path, locale):
        """Return the path after a matched leading slash and locale.

        An exact match such as ``/en`` leaves an empty WSGI path."""
        return path[len(locale) + 1:]

    def set_locale(self, locale):
        """
        Set ``request.locale`` and store the preferred locale in a cookie
        for subsequent requests. Keep the current request's translation API.
        """
        if hasattr(request, 'locale'):
            del request.locale
        request.locale = locale
        response.set_cookie('locale', locale, path='/')
