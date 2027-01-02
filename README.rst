Bottle Utils
============

.. image:: https://github.com/takaakik/bottle-utils/actions/workflows/tests.yml/badge.svg
   :target: https://github.com/takaakik/bottle-utils/actions/workflows/tests.yml
   :alt: Tests and distribution checks

Bottle Utils is a lightweight collection of helpers for
`Bottle <https://bottlepy.org/>`_ applications. This independent fork of
Outernet Inc.'s work is alpha software. Report problems on the
`fork's issue tracker <https://github.com/takaakik/bottle-utils/issues>`_.

* **Form** binds and validates input. **HTML** builds tags and query strings.
* **i18n** selects locales and translations. **Lazy** defers function calls.
* **CSRF** checks form tokens. **Flash** carries signed messages between requests.
* **HTTP** serves streams and controls caching. **AJAX** selects XHR views.
* **Metadata** renders page and social tags. **Common** handles text, bytes
  and request URLs.

The library does not provide an ORM, authentication or session management.
See the `Form guide <docs/source/forms.rst>`_ for field limitations.
For example, ``EmailField`` alone does not validate email syntax.

**Upgrading Flash in this unreleased fork?** Set ``flash.secret`` before
upgrading. The fixed ``flash.SECRET`` has been removed, old Flash cookies
are discarded and messages must be ``str`` values. See the
`Flash guide <docs/source/flash.rst>`_ for migration and configuration.

.. start-guide

Installation
------------

The changes in this fork are **unreleased**. Install from this checkout
to use them. The version still reads ``2.0.post2``. Installing by name
from `PyPI <https://pypi.org/project/bottle-utils/>`_ selects the published
distribution and does not fetch this fork's changes.

* Python 3.11 or later, tested on 3.11, 3.12, 3.13, 3.14 and 3.15
* Bottle 0.13.0 or later
* python-dateutil 2.9.0 or later

Run these commands in a POSIX shell. On Windows, activate the environment
with ``.venv\\Scripts\\Activate.ps1`` in PowerShell instead of ``. .venv/bin/activate``.

.. code-block:: console

   $ git clone https://github.com/takaakik/bottle-utils.git
   $ cd bottle-utils
   $ python -m venv .venv
   $ . .venv/bin/activate
   $ python -m pip install --upgrade pip
   $ python -m pip install .

Use ``import bottle_utils`` in Python. The distribution name uses a hyphen,
while the import name uses an underscore.

Quick start
-----------

Validate a dictionary without a running server or a Bottle request.

.. code-block:: python

    from bottle_utils.form import Form, IntegerField, InRangeValidator, Required

    class Booking(Form):
        seats = IntegerField(validators=[Required(), InRangeValidator(1, 6)])

    booking = Booking({'seats': '2'})
    assert booking.is_valid()
    assert booking.processed_data == {'seats': 2}

    invalid = Booking({'seats': '7'})
    assert not invalid.is_valid()
    assert invalid.seats.error

In a Bottle handler, use ``Booking(request.forms)`` for URL-encoded or
multipart text. Forms decode URL-encoded input automatically and accept
``Booking(request.forms.decode())`` as well. Check ``is_valid()`` before using
the full result. Failed forms can still contain successfully processed fields.
Malformed input can fail before validation. See the
`form binding guide <docs/source/forms.rst#binding-text-and-files>`_ for HTTP
400 handling and multipart limits.

Use ``MultiValueField`` to collect all values submitted under the same name:

.. code-block:: python

    from bottle import MultiDict
    from bottle_utils.form import Form, MultiValueField, Required

    class Preferences(Form):
        topics = MultiValueField(validators=[Required()])

    data = MultiDict()
    data.append('topics', 'art')
    data.append('topics', 'music')
    preferences = Preferences(data)
    assert preferences.is_valid()
    assert preferences.processed_data == {'topics': ['art', 'music']}

See the `checkbox and multiple-select examples
<docs/source/forms.rst#checkbox-groups-and-multiple-selections>`_ for validation details.

Development
-----------

Activate the virtual environment and run the following commands from the
repository root. For development, replace the final installation command
above with an editable install. Use a current pip with ``--group`` support.

.. code-block:: console

   $ python -m pip install -e .
   $ python -m pip install --group test

On Python 3.13 through 3.15, run the tests directly with pytest.

.. code-block:: console

   $ python -m pytest -W error tests/

On Python 3.11 and 3.12, use tox for the strict test run. Its configuration
displays the known WebOb warning about the deprecated ``cgi`` module and
treats other warnings as errors.

Testing with tox
~~~~~~~~~~~~~~~~

Install the Python interpreters you want to test. Each tox environment
installs the ``test`` dependency group, checks dependencies with
``pip check`` and runs pytest. For example, to test Python 3.11 with the
minimum and latest resolvable runtime dependencies, run the following.

.. code-block:: console

   $ python -m pip install "tox>=4.30,<5"
   $ python -m tox run -e py311-min,py311-latest

Use ``python -m tox run`` for the full matrix (Python 3.11 through 3.15).
The ``min`` environments pin Bottle 0.13.0 and python-dateutil 2.9.0.
Recreate an existing environment with ``-r`` to resolve dependencies again.

GitHub Actions runs the matrix on pushes and pull requests. A separate job
builds the wheel and source distribution and runs ``twine check --strict``.

Documentation
~~~~~~~~~~~~~

Install the ``docs`` group alongside the editable package and build the
English reStructuredText documentation with warnings treated as errors.

.. code-block:: console

   $ python -m pip install --group docs
   $ python -m sphinx -E -a -n -W -b html docs/source docs/build/html

Open ``docs/build/html/index.html`` in a browser.

.. end-guide

License
-------

Copyright (c) 2014, Outernet Inc. All rights reserved.
See the `BSD-2-Clause-Views license
<https://github.com/takaakik/bottle-utils/blob/master/LICENSE>`_ for the full terms.
