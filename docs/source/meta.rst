Social metadata (``bottle_utils.meta``)
=======================================

Use :class:`~bottle_utils.meta.SimpleMetadata` for a page title and
description. Pass plain strings and call ``render()`` or ``str()`` to
generate HTML for the document head. Rendering reads the current attributes.
Empty values produce no tags.

.. code-block:: python

    from bottle_utils.meta import SimpleMetadata

    page = SimpleMetadata('日本語 & 한국어 🌸', 'A "quote" & <text>')
    assert str(page) == (
        '<title>日本語 &amp; 한국어 🌸</title>'
        '<meta name="description" content="A &quot;quote&quot; &amp; <text>">'
    )
    assert SimpleMetadata().render() == ''

Social tags in a Bottle route
-----------------------------

:class:`~bottle_utils.meta.Metadata` adds Open Graph, Twitter and schema.org
itemprop tags. It emits a subset of these vocabularies. Check any additional
requirements of the services you target.

.. code-block:: python

    from bottle import Bottle, template
    from bottle_utils.meta import Metadata

    app = Bottle()

    @app.get('/story')
    def story():
        page = Metadata(
            title='日本語 & 한국어 🌸',
            description='She said "hello" & left.',
            thumbnail='https://images.example.org/story.png',
            url='/story',
        )
        return template('<html><head>{{!page}}</head><body></body></html>',
                        page=page)

For a request to ``http://[::1]:8080/story`` the page URL becomes
``http://[::1]:8080/story``. The absolute image URL stays unchanged.
URL expansion happens at construction time. Assigning a new attribute
later bypasses that step.

Paths and trust
---------------

:meth:`~bottle_utils.meta.Metadata.make_full` uses
:func:`bottle_utils.common.full_url` for paths. It keeps IPv6 brackets and
explicit nonzero ports, including standard ports. Supply the leading slash,
any mount prefix, percent encoding and query yourself. A path like
``story`` is appended directly to the origin, without a separating slash.
This helper does not resolve directory-relative references.

Only a case-sensitive ``http`` prefix bypasses expansion for nonempty
strings. This includes HTTPS URLs in lowercase and unrelated strings such
as ``httpfoo``. Validate URL schemes, destinations and request host headers
separately. Use trusted absolute URLs when no request is available.

Rendering and escaping
----------------------

The title uses :func:`~bottle_utils.common.html_escape` for element text.
Meta tags use :func:`~bottle_utils.common.attr_escape` for double-quoted
values. Angle brackets and single quotes can remain literal inside those
quotes. Do not pre-escape the inputs. The raw SimpleTemplate expression
``{{!page}}`` above inserts the generated tags without escaping them again.
Use raw output only for trusted markup in the appropriate HTML context.
See :doc:`html` for other contexts.

Keep the attribute identifier passed to ``meta()`` under application
control. It is inserted verbatim. Use simple fixed identifiers for
``prop()`` and ``nameprop()`` because they currently escape the namespace
and name twice. The content value is escaped once.

Classes
-------

.. automodule:: bottle_utils.meta
   :members:
