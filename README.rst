Bottle Utils
============

.. image:: https://github.com/takaakik/bottle-utils/actions/workflows/tests.yml/badge.svg
   :target: https://github.com/takaakik/bottle-utils/actions/workflows/tests.yml
   :alt: Tests and distribution checks

Bottle Utils provides form validation, CSRF protection, flash messages,
HTML and HTTP helpers, translation tools and lazy evaluation for
`Bottle <https://bottlepy.org/>`_ applications.

This fork continues work originally developed by Outernet Inc. The project
is alpha quality. Report problems on the `fork's issue tracker
<https://github.com/takaakik/bottle-utils/issues>`_.

**Upgrading Flash in this unreleased fork?** Set ``flash.secret`` before
upgrading. The fixed ``flash.SECRET`` has been removed, old Flash cookies
are discarded and messages must be ``str`` values. See the
`Flash guide <docs/source/flash.rst>`_ for migration and configuration.

.. start-guide

Installation
------------

The changes in this fork are **unreleased**. Install from the checkout
below to use them. The package still reports version ``2.0.post2``.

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

Documentation
~~~~~~~~~~~~~

Install the ``docs`` group alongside the editable package and build the
English reStructuredText documentation with warnings treated as errors.

.. code-block:: console

   $ python -m pip install --group docs
   $ python -m sphinx -W --keep-going -b html docs/source docs/build/html

Open ``docs/build/html/index.html`` in a browser.

.. end-guide

License
-------

Copyright (c) 2014, Outernet Inc. All rights reserved.
See the `BSD-2-Clause-Views license
<https://github.com/takaakik/bottle-utils/blob/master/LICENSE>`_ for the full terms.
