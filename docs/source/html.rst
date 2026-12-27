Template helpers (``bottle_utils.html``)
========================================

Using SimpleTemplate
--------------------

Use ordinary ``{{...}}`` output for text. SimpleTemplate escapes it before
inserting it into the page. Raw ``{{!...}}`` output inserts the result
verbatim. Reserve it for markup whose structure and contents you control.

.. code-block:: python

    from bottle import template
    from bottle_utils import html
    from bottle_utils.common import html_escape

    title = 'Tea & <coffee>'
    heading = html.tag('h1', html_escape(title))
    print(template('<p>{{title}}</p>{{!heading}}', title=title, heading=heading))

This prints::

    <p>Tea &amp; &lt;coffee&gt;</p><h1>Tea &amp; &lt;coffee&gt;</h1>

Using ``{{heading}}`` would display the markup as text. Using ``{{!title}}``
would let the browser interpret part of the title as markup. A helper's
return value is a string and carries no indication of which inputs were
escaped.

You can pass the module explicitly as a template variable with ``h=html``.
Alternatively, assigning ``bottle.BaseTemplate.defaults['h'] = html`` after
importing ``bottle`` and ``html`` makes the helper available to templates
using those shared defaults. This can affect other applications and tests
in the same process.

Choosing what to escape
-----------------------

* **Text inside elements.** ``tag()`` and its aliases insert content
  verbatim, so nested markup is possible. For plain external text use
  :func:`bottle_utils.common.html_escape` once. It escapes angle brackets,
  ampersands, double quotes, tabs and line breaks. Leave trusted generated
  markup intact when nesting it.
* **Attribute values.** Pass original values to ``attr()`` and ``tag()``.
  They use :func:`bottle_utils.common.attr_escape` for double-quoted
  attributes. It escapes ampersands, double quotes, tabs and line breaks.
  It leaves single quotes and angle brackets unchanged. Do not reuse it
  for single-quoted or unquoted attributes. Pre-escaping a value such as
  ``A & B`` can produce ``A &amp;amp; B``.
* **Names and destinations.** Choose tag and attribute names in application
  code. The helpers do not validate them. For links and form actions,
  prefer application-generated destinations. Check allowed schemes and
  destinations separately before using external URLs. Quoting an attribute
  does not exclude dangerous URL schemes.

Neither escape function handles JavaScript, CSS or URL encoding. Keep
external values out of inline event handlers and style expressions.
See the `OWASP output encoding guidance
<https://cheatsheetseries.owasp.org/cheatsheets/Cross_Site_Scripting_Prevention_Cheat_Sheet.html>`_.

Redisplaying form values
------------------------

Keep raw input for validation and comparisons. Prepare display text only
where it becomes element content. Here the input value and option key go
into attributes unchanged by the caller. The textarea, option label and
link label need escaped text. The link destination is fixed.

.. code-block:: python

    from bottle import template
    from bottle_utils import html
    from bottle_utils.common import html_escape

    text = "A & B 'single' \"double\" <note> 日本語 한국어 🙂\nNext line"
    label = html_escape(text)
    parts = [
        html.vinput('title', {'title': text}),
        html.varea('notes', {'notes': label}),
        html.vselect('topic', [(text, label)], {}),
        html.link_other(label, '/topics', '/edit'),
    ]
    print(template('{{!controls}}', controls=''.join(parts)))

With a :doc:`form <forms>`, bind decoded text from ``request.forms.decode()``
and call ``form.is_valid()``. On failure, redisplay appropriate original
field values (for example, ``form.title.value``). Avoid redisplaying
passwords. Pass the form explicitly and use ordinary escaped output for
``{{form.title.error}}`` and ``{{form.error}}``. Use ``processed_data`` for
application logic after successful validation.

For checkboxes, pass submitted values to ``vcheckbox()`` and remember
that an unchecked control is normally absent. For selects, keep choice
keys and submitted values in their original form for comparison. Escape
external labels, including any label passed as ``empty``.

``html.form(method='POST', action='/', csrf=True)`` emits an opening tag
and a hidden input for an existing token. Close the form in the template.
Configure ``csrf.secret``, use ``@csrf_token`` to prepare the token on GET
and ``@csrf_protect`` to verify the POST. Rendering the hidden input alone
does not validate a submission. See :doc:`csrf` and the complete example
in :doc:`forms`.

Boolean attributes and empty options
------------------------------------

In HTML, the presence of a boolean attribute means true. Omit it for
false. Use a bare name such as ``checked``, an empty value or the attribute's
own name as its value (see the `HTML boolean attribute rules
<https://html.spec.whatwg.org/multipage/common-microsyntaxes.html#boolean-attributes>`_).

Currently ``attr('checked', None)`` returns just ``checked``. By contrast,
``tag()`` converts ``None`` to text before rendering attributes. This explains
the nonstandard ``checked="None"`` and ``selected="None"`` emitted by
the form helpers. Both still enable the boolean attribute. Passing
``False`` to ``tag()`` also leaves the attribute present.

An option's ``value`` is an ordinary string attribute. A ``None`` key or
the ``empty`` convenience option produces ``value="None"``, which submits
the nonempty text ``None``. For a required placeholder, use an explicit
empty string key such as ``('', 'Choose a topic')`` with matching
``SelectField`` choices and ``Required()``.

.. testsetup::

   from bottle_utils.html import tag

Data formatting
---------------

.. automodule:: bottle_utils.html

.. autofunction:: hsize
.. autofunction:: plur
.. autofunction:: strft
.. autofunction:: trunc
.. autofunction:: yesno
.. autofunction:: perc_range

HTML rendering
--------------

.. autofunction:: attr
.. autofunction:: tag
.. autofunction:: link_other(label, url, path, wrapper=SPAN, **kwargs)
.. autofunction:: vinput
.. autofunction:: varea
.. autofunction:: vcheckbox
.. autofunction:: vselect
.. autofunction:: form

URL handling
------------

Working with query strings
~~~~~~~~~~~~~~~~~~~~~~~~~~

Start with the raw query, without a leading ``?``. A :class:`QueryDict`
retains repeated values. It groups them by key when iterating or writing
the query, so the original order across different keys can change.
The following example also shows why parsing and writing a query is
unsuitable for preserving its exact bytes.

.. code-block:: python

    from bottle_utils.html import QueryDict, urlquote, urlunquote

    q = QueryDict('x=a+b&flag&x=%2B&empty=&bad=%FF')
    assert q['x'] == '+'
    assert q.getall('x') == ['a b', '+']
    assert list(q.allitems()) == [
        ('x', 'a b'), ('x', '+'), ('flag', ''), ('empty', ''), ('bad', 'ÿ')
    ]
    assert q.to_qs() == '?x=a%20b&x=%2B&flag=&empty=&bad=%C3%BF'
    assert QueryDict().to_qs() == '?'
    assert q.set_qparam(x='one').add_qparam(x='two').del_qparam('bad') is q
    assert q.getall('x') == ['one', 'two']

    text = '日本語 한국어 🙂 + 100%'
    assert urlunquote(urlquote(text)) == text
    assert urlunquote('a+b%FF') == 'a+b\ufffd'
    assert urlquote('%2F') == '%252F'

Use the instance methods to edit a query without a request. The module
functions also accept a nonempty string or a nonempty ``QueryDict``.
They fall back to the current request for falsy inputs, even ``''`` or
an empty ``QueryDict``. To start from an empty query, call the methods
on ``QueryDict()`` directly.

.. autoclass:: QueryDict
   :members: __init__, add_qparam, set_qparam, del_qparam, to_qs
.. autofunction:: add_qparam
.. autofunction:: set_qparam
.. autofunction:: del_qparam
.. autofunction:: to_qs

Quoting and building URLs
~~~~~~~~~~~~~~~~~~~~~~~~~

.. autofunction:: urlquote

   Return percent-encoded text. Strings are converted to UTF-8 bytes
   using :func:`bottle_utils.common.to_bytes`. Bytes pass through to the
   quoting step. Slashes remain literal. A space becomes ``%20``, a plus
   becomes ``%2B`` and a percent sign becomes ``%25``.

.. autofunction:: urlunquote

   Decode percent escapes from text or bytes and return text. Invalid
   UTF-8 bytes are replaced with the Unicode replacement character.
   A literal plus stays a plus. :class:`QueryDict` uses different rules
   for plus signs and undecodable bytes.

Pass unquoted values to :func:`quoted_url` and :func:`to_qs`. For a
Bottle query containing UTF-8 data, use ``request.query.decode()`` when
the values still need decoding. Avoid passing the already quoted result
of :func:`quote_dict` back through either helper.

The following example uses WebTest from the test dependency group.
It simulates a mount at ``/sub``. The named route includes the mount.
The module-level :func:`to_qs` uses only the application path, while
:meth:`QueryDict.to_qs` returns just the query.

.. code-block:: python

    from bottle import Bottle
    from webtest import TestApp
    from bottle_utils import common, html

    app = Bottle()

    @app.get('/item/<name>', name='item')
    def item(name):
        return name

    @app.get('/search')
    def search():
        q = html.add_qparam(x='+')
        return dict(
            query=q.to_qs(),
            path=html.to_qs(q),
            empty=html.to_qs({}),
            link=html.quoted_url('item', name='日本語', q='%2F'),
            relative=html.full_url('/x'),
            absolute=html.full_url('/x', with_scheme=True),
            explicit=common.full_url('/x'),
        )

    client = TestApp(app, extra_environ={'SCRIPT_NAME': '/sub'})
    result = client.get('/search?x=a+b&flag=', headers={'Host': '[::1]:8080'}).json
    assert result['query'] == '?x=a%20b&x=%2B&flag='
    assert result['path'] == '/search' + result['query']
    assert result['empty'] == '/search?'
    assert result['link'] == '/sub/item/%E6%97%A5%E6%9C%AC%E8%AA%9E?q=%252F'
    assert result['relative'] == '//[::1]:8080/x'
    assert result['absolute'] == 'http://[::1]:8080/x'
    standard = client.get('/search', headers={'Host': '[::1]:80'}).json
    assert standard['absolute'] == 'http://[::1]/x'
    assert standard['explicit'] == 'http://[::1]:80/x'

.. autofunction:: quote_dict
.. autofunction:: quoted_url
.. autofunction:: full_url
