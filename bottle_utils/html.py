# -*- coding: utf-8 -*-

import functools

from urllib.parse import parse_qsl, quote, unquote

from decimal import Decimal
from dateutil.parser import parse
from bottle import request, MultiDict

from .common import _urlparts, to_bytes, to_unicode, attr_escape, html_escape


SIZES = 'KMGTP'
FERR_CLS = 'form-errors'
FERR_ONE_CLS = 'form-error'
ERR_CLS = 'field-error'
HTTP_PORTS = (80, 443)


urlquote = lambda value: quote(to_bytes(value))
urlunquote = lambda value: to_unicode(unquote(value))


class QueryDict(MultiDict):
    """
    A mutable ``bottle.MultiDict`` built from a raw query string.

    Pass text such as ``request.query_string`` without a leading question
    mark. The default is an empty string. Fields are separated by ``&``.
    Both ``flag`` and ``flag=`` supply an empty value. A plus sign means a
    space, so encode a literal plus as ``%2B``.

    Percent escapes are decoded as UTF-8. Each undecodable byte is mapped
    to the corresponding Latin-1 character. Different spellings can thus
    produce the same key. Ordinary lookup returns its last value and
    ``getall(key)`` returns all its values in input order. ``allitems()``
    yields pairs grouped by key in first-seen key order.

    Serialization quotes text as UTF-8. It can change the original spelling
    and interleaving of pairs. String conversion omits the question mark,
    while addition to a string includes it::

        >>> q = QueryDict('a=1&b=2')
        >>> str(q)
        'a=1&b=2'
        >>> 'foo' + q
        'foo?a=1&b=2'

    The three mutation methods return the same object for chaining::

        >>> q = QueryDict('a=1&b=2')
        >>> q.del_qparam('a').set_qparam(b=3).add_qparam(d=2, k=12) is q
        True
        >>> str(q)
        'b=3&d=2&k=12'

    The module helpers can start a chain from a string::

        >>> qs = 'a=1&b=2'
        >>> q = add_qparam(qs, c=2).set_qparam(a=2)
        >>> str(q)
        'a=2&b=2&c=2'
    """

    # Map only the bytes that surrogateescape could not decode as UTF-8.
    _surrogate_to_latin1 = {0xDC00 + b: b for b in range(0x80, 0x100)}

    def __init__(self, qs=''):
        if isinstance(qs, (bytes, bytearray)):
            raise TypeError('expected str')
        if not isinstance(qs, str):
            raise AttributeError('expected str')

        pairs = parse_qsl(qs, keep_blank_values=True, encoding='utf-8',
                          errors='surrogateescape', separator='&')
        super(QueryDict, self).__init__()
        for key, value in pairs:
            self.append(key.translate(self._surrogate_to_latin1),
                        value.translate(self._surrogate_to_latin1))

    def add_qparam(self, **params):
        """
        Append each keyword value as text, retaining earlier values. Return self.
        """
        for param, value in params.items():
            self.append(param, to_unicode(value))
        return self

    def set_qparam(self, **params):
        """
        Replace all values for each keyword with one text value. Return self.
        """
        for param, value in params.items():
            self.replace(param, to_unicode(value))
        return self

    def del_qparam(self, *params):
        """
        Remove all values for the named keys, ignoring missing keys. Return self.
        """
        for param in params:
            try:
                del self[param]
            except KeyError:
                pass
        return self

    def to_qs(self):
        """
        Return a new string starting with ``?``, even for an empty query.
        No request or path is involved. The mapping is unchanged.
        """
        return '?' + str(self)

    def __radd__(self, other):
        return other + str(self.to_qs())

    def __add__(self, other):
        return str(self.to_qs()) + other

    def __str__(self):
        return '&'.join(['{}={}'.format(urlquote(k), urlquote(v))
                         for k, v in self.allitems()])


# DATA FORMATTING


def plur(word, n, plural=lambda n: n != 1,
         convert=lambda w, p: w + 's' if p else w):
    """
    Return ``convert(word, plural(n))``. For a string and a numeric count,
    the defaults append ``s`` unless the count equals one. Supply a custom
    converter for irregular forms or use gettext for language-specific rules.

    Here are some simple examples::

        >>> plur('book', 1)
        'book'
        >>> plur('book', 2)
        'books'

        # But it's a bit naive
        >>> plur('box', 2)
        'boxs'

    The latter can be fixed like this::

        >>> exceptions = ['box']
        >>> def pluralize(word, is_plural):
        ...    if not is_plural:
        ...        return word
        ...    if word in exceptions:
        ...        return word + 'es'
        ...    return word + 's'
        >>> plur('book', 2)
        'books'
        >>> plur('box', 2, convert=pluralize)
        'boxes'
    """
    return convert(word, plural(n))


def hsize(size, unit='B', step=1024, rounding=2, sep=' '):
    """
    Format a finite nonnegative size as text using ``Decimal`` arithmetic.

    Pass a number or decimal string. Each division by ``step`` (use a value
    greater than one) advances the prefix through K, M, G, T and P. Division
    occurs only above the threshold, so 1024 displays as ``1024.00 B`` with
    the defaults. Larger prefixes are unavailable and can raise ``IndexError``.
    The result is rounded and formatted with ``rounding`` decimal places,
    then ``sep`` and the prefixed unit.

    Example::

        >>> hsize(12)
        '12.00 B'
        >>> hsize(1030)
        '1.01 KB'
        >>> hsize(1536)
        '1.50 KB'
        >>> hsize(2097152)
        '2.00 MB'
        >>> hsize(12, sep='')
        '12.00B'
    """
    size = Decimal(size)
    order = -1
    while size > step:
        size /= step
        order += 1
    if order < 0:
        return '%.{}f%s%s'.format(rounding) % (round(size, rounding), sep,
                                               unit)
    return '%.{}f%s%s%s'.format(rounding) % (round(size, rounding), sep,
                                             SIZES[order], unit)


def trunc(s, chars):
    """
    Return the input string unchanged if it fits within ``chars`` characters.
    Otherwise take the first ``chars`` characters and append three dots.
    Use a nonnegative integer limit. Slicing ignores word and markup boundaries::

        >>> trunc('foobarbaz', 6)
        'foobar...'
    """
    if len(s) <= chars:
        return s
    return s[:chars] + '...'


def yesno(val, yes='yes', no='no'):
    """
    Return ``yes`` for a truthy value and ``no`` otherwise. The defaults are
    strings. Custom results are returned without conversion.

    Examples::

        >>> yesno(True)
        'yes'
        >>> yesno(False)
        'no'
        >>> yesno(True, 'available', 'not available')
        'available'
    """
    return yes if val else no


def strft(ts, fmt):
    """
    Parse date or time text with python-dateutil and return a string
    formatted with ``datetime.strftime(fmt)``. For predictable results,
    provide a complete date and use numeric format codes.

    Invalid dates can raise ``ValueError``, out-of-range inputs can raise
    ``OverflowError`` and unsupported input types can raise ``TypeError``.
    """
    return parse(ts).strftime(fmt)


# HTML


def attr(name, value=None):
    """
    Render a trusted attribute name and an optional value::

        >>> attr('src', '/images?src=foo.png&w=12')
        'src="/images?src=foo.png&amp;w=12"'

    Values are converted to text and escaped for double quotes with
    :func:`bottle_utils.common.attr_escape`. Pass the original value.
    The name and any URL scheme are unchecked. With ``None`` the name
    alone is emitted. An empty string still gets quotes::

        >>> attr('disabled', None)
        'disabled'
        >>> attr('value', '')
        'value=""'
    """
    if value is not None:
        value = to_unicode(value)
        value = attr_escape(value)
        return '%s="%s"' % (name, value)
    return name


def tag(name, content='', nonclosing=False, **attrs):
    """
    Return markup using a trusted tag name and trusted attribute names.

    Leading underscores are stripped from attribute names. Values are
    converted to text before :func:`attr` escapes them, so ``None`` becomes
    the string ``"None"``. Omit an attribute to leave it out. With
    ``nonclosing=True`` only the opening tag is emitted.

    Content is inserted verbatim. For ordinary text, escape it once with
    :func:`bottle_utils.common.html_escape`. Only pass prebuilt markup
    when its contents are trusted for this position::

        >>> tag('p', 'content', _class="note", _id="note1")
        '<p class="note" id="note1">content</p>'

    A non-string iterable produces one element per item.

        >>> tag('span', ['a', 'b', 'c'])
        '<span>a</span><span>b</span><span>c</span>'

    Neither names nor URL schemes are validated::

        >>> tag('p', html_escape('A & B'))
        '<p>A &amp; B</p>'

    ``SPAN``, ``UL``, ``LI``, ``P``, ``A``, ``BUTTON``, ``TEXTAREA``,
    ``OPTION`` and ``SELECT`` supply the corresponding tag name.
    ``INPUT`` emits an opening tag only. ``HIDDEN(n, v)`` builds
    a hidden input and ``SUBMIT`` builds a submit button. All share the
    same escaping rules.
    """
    open_tag = '<%s>' % name
    close_tag = '</%s>' % name
    attrs = ' '.join([attr(k.lstrip('_'), to_unicode(v))
                      for k, v in attrs.items()])
    if attrs:
        open_tag = '<%s %s>' % (name, attrs)
    if nonclosing:
        content = ''
        close_tag = ''
    if not isinstance(content, str):
        try:
            return ''.join(['%s%s%s' % (open_tag, to_unicode(c), close_tag)
                            for c in content])
        except TypeError:
            pass
    return '%s%s%s' % (open_tag, to_unicode(content), close_tag)


SPAN = functools.partial(tag, 'span')
UL = functools.partial(tag, 'ul')
LI = functools.partial(tag, 'li')
P = functools.partial(tag, 'p')
A = functools.partial(tag, 'a')
INPUT = functools.partial(tag, 'input', nonclosing=True)
BUTTON = functools.partial(tag, 'button')
SUBMIT = functools.partial(BUTTON, _type='submit')
HIDDEN = lambda n, v: INPUT(_name=n, value=v, _type='hidden')
TEXTAREA = functools.partial(tag, 'textarea')
BUTTON = functools.partial(tag, 'button')
OPTION = functools.partial(tag, 'option')
SELECT = functools.partial(tag, 'select')


def vinput(name, values, **attrs):
    """
    Render an input with ``name`` as its default ID.

    The value from ``values.get(name)`` is escaped as an attribute.
    Missing or ``None`` input supplies no value. Pass plain text::

        >>> vinput('foo', {})
        '<input name="foo" id="foo">'
        >>> vinput('foo', {'foo': 'A & B'})
        '<input name="foo" value="A &amp; B" id="foo">'

    Additional attributes go to :func:`tag`. For example::

        >>> vinput('foo', {}, _type='email')
        '<input name="foo" type="email" id="foo">'
    """
    attrs.setdefault('_id', name)
    value = values.get(name)
    if value is None:
        return INPUT(_name=name, **attrs)
    return INPUT(_name=name, value=value, **attrs)


def varea(name, values, **attrs):
    """
    Render a textarea with ``name`` as its default ID.

    Missing or ``None`` input leaves the textarea empty. Unlike :func:`vinput`,
    the bound value is inserted as content without escaping. Escape external
    text in a separate display mapping::

        >>> varea('foo', {'foo': html_escape('A < B')})
        '<textarea name="foo" id="foo">A &lt; B</textarea>'
    """
    attrs.setdefault('_id', name)
    value = values.get(name)
    if value is None:
        return TEXTAREA(_name=name, **attrs)
    return TEXTAREA(value, _name=name, **attrs)


def vcheckbox(name, value, values, default=False, **attrs):
    """
    Render a checkbox with an escaped value attribute and no label.

    Supply a mapping of names to strings or iterables of values. When
    available, ``values.getall(name)`` supplies all submitted values.
    The helper compares string representations and uses ``default`` when
    the name is missing. An unchecked checkbox is normally absent on POST,
    so reserve ``default=True`` for initial display. Let the helper set
    ``checked`` rather than passing it as an extra attribute::

        >>> ' checked' in vcheckbox('foo', 'bar', {'foo': 'bar'})
        True
        >>> ' checked' in vcheckbox('foo', 'bar', {'foo': ['foo', 'bar', 'baz']})
        True
        >>> ' checked' in vcheckbox('foo', 'bar', {'foo': ['foo', 'baz']})
        False
        >>> ' checked' in vcheckbox('foo', 'bar', {}, default=True)
        True
    """
    attrs.setdefault('_id', name)
    if name in values:
        try:
            values = values.getall(name)
        except AttributeError:
            values = values.get(name, [])
        if isinstance(values, str):
            if str(value) == str(values):
                attrs['checked'] = None
        elif str(value) in [str(v) for v in values]:
            attrs['checked'] = None
    elif default:
        if default:
            attrs['checked'] = None
    elif 'checked' in attrs:
        del attrs['checked']
    return INPUT(_type='checkbox', _name=name, value=value, **attrs)


def vselect(name, choices, values, empty=None, **attrs):
    """
    Render a select from ``(value, label)`` pairs.

    Option values are escaped as attributes. Labels are inserted verbatim,
    so escape external label text only. Selection compares each value with
    ``values.get(name)`` as strings::

        >>> vselect('foo', [(1, html_escape('A & B'))], {})
        '<select name="foo" id="foo"><option value="1">A &amp; B</option></select>'

    Use an explicit empty string for a placeholder that submits empty text.
    A ``None`` key becomes the literal string ``"None"`` and can match missing
    input. A truthy ``empty`` label prepends an option with that same literal
    value, so it does not submit empty text::

        >>> ' selected' in vselect('foo', [(1, 'one')], {'foo': '1'})
        True
        >>> vselect('foo', [('', '---')], {})
        '<select name="foo" id="foo"><option value="">---</option></select>'
    """
    attrs.setdefault('_id', name)
    value = values.get(name)
    options = []
    for val, label in choices:
        if str(val) == str(value):
            options.append(OPTION(label, value=val, selected=None))
        else:
            options.append(OPTION(label, value=val))
    if empty:
        options.insert(0, OPTION(empty, value=None))
    return SELECT(''.join(options), _name=name, **attrs)


def form(method=None, action=None, csrf=False, multipart=False, **attrs):
    """
    Render open form tag. This function renders the open form tag with
    additional features, such as faux HTTP methods, CSRF token, and multipart
    support.

    All parameters are optional. Using this function without any argument has
    the same effect as naked form tag without any attributes.

    Method names can be either lowercase or uppercase.

    The methods other than GET and POST are faked using a hidden input with
    ``_method`` name and uppercase name of the HTTP method. The form will use
    POST method in this case. Server-side support is required for this feature
    to work.

    With ``multipart=True`` the form uses ``multipart/form-data``. Use a
    trusted action URL. Attribute escaping does not validate the target.
    Extra keywords become attributes via :func:`tag`.

    With ``csrf=True``, append the hidden input for the current token.
    Prepare it with :func:`bottle_utils.csrf.csrf_token` and validate the
    POST with :func:`bottle_utils.csrf.csrf_protect`. Supply the closing
    form tag separately.

    """
    method = method and method.upper()
    if not method:
        faux_method = False
    elif method in ['GET', 'POST']:
        attrs['method'] = method
        faux_method = False
    else:
        attrs['method'] = 'POST'
        faux_method = True
    if multipart:
        attrs['enctype'] = 'multipart/form-data'
    if action is not None:
        attrs['action'] = action
    s = tag('form', nonclosing=True, **attrs)
    if faux_method:
        s += HIDDEN('_method', method)
    if csrf:
        # Import csrf_tag here to avoid circular dependency, since the csrf
        # module uses functions from this module
        from .csrf import csrf_tag
        s += csrf_tag()
    return s


def link_other(label, url, path, wrapper=SPAN, **kwargs):
    """
    Render an anchor unless ``url`` equals ``path``. On equality, call
    ``wrapper(label, **kwargs)`` instead. The default wrapper is ``SPAN``.

    The anchor escapes ``url`` as a double-quoted attribute. Validate the
    destination separately. The anchor and default wrapper insert the
    label verbatim. Escape external text before passing it as the label::

        >>> link_other('foo', '/here', '/there')
        '<a href="/here">foo</a>'
        >>> link_other('foo', '/there', '/there')
        '<span>foo</span>'

    You can customize the appearance of the label in the case URLs match by
    customizing the wrapper::

        >>> link_other('foo', '/there', '/there',
        ...            wrapper=lambda l, **kw: l + 'bar')
        'foobar'

    Note that the wrapper lambda function has wild-card keyword arguments. The
    wrapper function accepts the same extra keyword arguments that the anchor
    function does, so if you have common classes and similar attributes, you
    can specify them as extra keyword arguments and use any of the helper
    functions in this module.::

        >>> link_other('foo', '/here', '/there', wrapper=BUTTON, _class='cls')
        '<a href="/here" class="cls">foo</a>'
        >>> link_other('foo', '/there', '/there', wrapper=BUTTON, _class='cls')
        '<button class="cls">foo</button>'

    """
    if url == path:
        return wrapper(label, **kwargs)
    return A(label, href=url, **kwargs)


def quote_dict(mapping):
    """
    Return a new :class:`QueryDict` with URL-quoted keys and values.

    Pass unquoted data. Use every pair from ``allitems()`` when available,
    otherwise use ``items()``. The input is unchanged. The stored strings
    already contain escapes, so serializing the result with ``str()`` can
    quote the percent signs again.
    """
    try:
        pairs = mapping.allitems()
    except AttributeError:
        pairs = mapping.items()
    qdict = QueryDict()
    for k, v in pairs:
        qdict[urlquote(k)] = urlquote(v)
    return qdict


def quoted_url(route, **params):
    """
    Build a URL for a named route on the current request's application.

    Supply unquoted path and query values. Bottle builds the path from the
    quoted parameters and encodes the remaining parameters as a query.
    Only in the query, undo one layer of percent escaping (``%25`` to ``%``).
    An input like ``%2F`` represents literal text, not a slash.

    Custom route filters must escape literal question marks and hash signs
    in their output to keep them part of the path.
    """
    url = request.app.get_url(route, **quote_dict(params))
    location, hash_mark, fragment = url.partition('#')
    path, sep, query = location.partition('?')
    # Bottle escapes the percent signs in pre-quoted query parameters.
    return path + sep + query.replace('%25', '%') + hash_mark + fragment


def full_url(path='', with_scheme=False):
    """
    Return a URL using the current request host and an optional path.

    Hostnames, IPv4 and bracketed IPv6 are supported. The default prefix
    is ``//``. Set ``with_scheme=True`` to include the request scheme.
    Ports 80 and 443 are omitted regardless of scheme. Other ports are
    retained. :func:`bottle_utils.common.full_url` includes the scheme,
    defaults to a slash and retains explicitly supplied standard ports.

    Supply a leading slash for a nonempty path. The path is appended
    verbatim without adding the mount or query. This helper does not
    validate Host or X-Forwarded-Host. Use trusted request data.
    """

    parts = _urlparts(request)
    domain = parts.netloc
    port = parts.port
    if port is not None:
        # SplitResult has identified a port. Keep the original host spelling.
        domain = domain.rpartition(':')[0]
        if port not in HTTP_PORTS:
            domain += ':' + str(port)
    scheme = parts.scheme + '://' if with_scheme else '//'
    return ''.join([scheme, domain, path])


def to_qs(mapping):
    """
    Append ``?`` and the quoted mapping to ``request.path`` as a string.

    The path excludes ``SCRIPT_NAME``. The existing query is not merged.
    An empty mapping leaves a trailing question mark. Provide decoded
    keys and values. Repeated pairs from ``allitems()`` are grouped by key.
    The source mapping is unchanged. See also :meth:`QueryDict.to_qs`.
    """
    qs = ['{}={}'.format(k, v) for k, v in quote_dict(mapping).allitems()]
    return request.path + '?' + '&'.join(qs)


_to_qdict = lambda qs: QueryDict(qs) if isinstance(qs, str) else qs


def add_qparam(qs=None, **params):
    """
    Append keyword values and return a :class:`QueryDict`.

    A nonempty query string creates a new object. A nonempty
    :class:`QueryDict` is modified in place. Omitted or falsy input,
    including an empty mapping, selects ``request.query_string`` instead.
    The same input rules apply to :func:`set_qparam` and :func:`del_qparam`.

    Example::

        >>> q = add_qparam('a=1', b=2)
        >>> str(q)
        'a=1&b=2'
        >>> q = add_qparam('a=1', a=2)
        >>> str(q)
        'a=1&a=2'
    """
    qs = qs or request.query_string
    qs = _to_qdict(qs)
    return qs.add_qparam(**params)


def set_qparam(qs=None, **params):
    """
    Replace all values for each supplied key, adding missing keys.
    Return a :class:`QueryDict` using the input rules of :func:`add_qparam`.
    """
    qs = qs or request.query_string
    qs = _to_qdict(qs)
    return qs.set_qparam(**params)


def del_qparam(qs=None, *params):
    """
    Remove every occurrence of the positional keys after ``qs``.
    Pass ``None`` first to use the request query. Missing keys are ignored.
    Return a :class:`QueryDict` using the input rules of :func:`add_qparam`.
    """
    qs = qs or request.query_string
    qs = _to_qdict(qs)
    return qs.del_qparam(*params)


def perc_range(n, min_val, max_val, rounding=2):
    """
    Return a numeric percentage for ascending numeric bounds.

    Clamp to 0 through 100 before applying ``round`` with ``rounding``
    decimal places. Integer inputs can produce a float, even at zero
    decimal places. Equal integer or float bounds raise ``ZeroDivisionError``.
    Reversed bounds are unchecked and can produce negative percentages::

        >>> perc_range(40, 20, 60)
        50.0
    """
    return round(
        min([1, max([0, n - min_val]) / (max_val - min_val)]) * 100, rounding)
