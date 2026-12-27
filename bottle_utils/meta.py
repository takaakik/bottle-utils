"""HTML title, description and social metadata tags.

.. moduleauthor:: Outernet Inc <hello@outernet.is>
"""

from .common import attr_escape, html_escape, full_url


class MetaBase(object):
    """Base for HTML metadata. Calling ``str(instance)`` calls :meth:`render`."""

    def render(self):
        """Return an empty string. Subclasses append their own HTML."""
        return ''

    def __str__(self):
        return self.render()


class SimpleMetadata(MetaBase):
    """Store optional ``title`` and ``description`` strings as attributes.

    Both default to empty strings. Rendering omits each falsy value.
    Supply plain text. Truthy values without a suitable ``replace``
    method can raise ``AttributeError`` or ``TypeError`` during escaping.
    """
    def __init__(self, title='', description=''):
        self.title = title
        self.description = description

    @staticmethod
    def meta(attr, name, value):
        """Return one ``<meta>`` tag with ``attr="name"`` and ``content="value"``.

        Use a trusted attribute identifier for ``attr``. It is inserted
        verbatim. Both ``name`` and ``value`` are escaped as double-quoted
        attribute values.
        """
        return '<meta %s="%s" content="%s">' % (attr, attr_escape(name),
                                                attr_escape(value))

    def simple(self, name, value):
        """Return a ``<meta name="..." content="...">`` tag for two strings."""
        return self.meta('name', name, value)


    def render(self):
        """Return the escaped title and description tags as a single HTML string."""
        s = ''
        if self.title:
            s += '<title>%s</title>' % html_escape(self.title)
        if self.description:
            s += self.simple('description', self.description)
        return super(SimpleMetadata, self).render() + s


class Metadata(SimpleMetadata):
    """Extend :class:`SimpleMetadata` with social tags for four optional strings.

    Pass plain text for ``title`` and ``description``, an image URL for
    ``thumbnail`` and the page URL for ``url``. All default to empty strings.
    The constructor expands nonempty URL arguments using :meth:`make_full`
    and stores the results on the instance. Missing URLs become empty strings.
    """
    def __init__(self, title='', description='', thumbnail='', url=''):
        super(Metadata, self).__init__(title, description)
        if (not thumbnail) or thumbnail.startswith('http'):
            self.thumbnail = thumbnail
        self.thumbnail = thumbnail and self.make_full(thumbnail) or ''
        self.url = url and self.make_full(url) or ''

    @staticmethod
    def make_full(url):
        """Return ``url`` unchanged if falsy or starting with lowercase ``http``.

        Otherwise append the path to the current request origin using
        :func:`bottle_utils.common.full_url`. Include a leading slash.
        This prefix check accepts even ``httpfoo`` and does not validate URLs.
        A truthy non-string may raise ``AttributeError`` or ``TypeError``.
        """
        if (not url) or url.startswith('http'):
            return url
        return full_url(url)

    def prop(self, namespace, name, value):
        """Return a tag with ``property="namespace:name"`` and escaped content."""
        prop_name = '%s:%s' % (attr_escape(namespace), attr_escape(name))
        return self.meta('property', prop_name, value)

    def nameprop(self, namespace, name, value):
        """Return a tag with ``name="namespace:name"`` and escaped content."""
        prop_name = '%s:%s' % (attr_escape(namespace), attr_escape(name))
        return self.meta('name', prop_name, value)

    def itemprop(self, name, value):
        """Return an ``itemprop`` meta tag for the given name and content."""
        return self.meta('itemprop', name, value)

    def twitterprop(self, name, value):
        """Return a ``twitter:`` tag using :meth:`nameprop`."""
        return self.nameprop('twitter', name, value)

    def ogprop(self, name, value):
        """Return an Open Graph ``og:`` tag using :meth:`prop`."""
        return self.prop('og', name, value)

    def render(self):
        """Return basic HTML followed by Open Graph, Twitter and itemprop tags.

        Only truthy attributes contribute tags. The thumbnail maps to
        ``image`` and the itemprop title maps to ``name``.
        """
        s = ''
        if self.title:
            s += self.ogprop('title', self.title)
            s += self.twitterprop('title', self.title)
            s += self.itemprop('name', self.title)
        if self.description:
            s += self.ogprop('description', self.description)
            s += self.twitterprop('description', self.description)
            s += self.itemprop('description', self.description)
        if self.thumbnail:
            s += self.ogprop('image', self.thumbnail)
            s += self.twitterprop('image', self.thumbnail)
            s += self.itemprop('image', self.thumbnail)
        if self.url:
            s += self.ogprop('url', self.url)
            s += self.twitterprop('url', self.url)
            s += self.itemprop('url', self.url)
        return super(Metadata, self).render() + s

