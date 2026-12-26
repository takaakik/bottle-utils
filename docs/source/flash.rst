Flash messages (``bottle_utils.flash``)
=======================================

Flash messages are messages that are generated in one handler and displayed to
the user in another. Commonly, this is done when you want to redirect to
another path and still show the results of an operation performed in another.
One example would be "You have logged out" message after logging the user out.

There are several ways to do this, but storing the message in a cookie is the
most straightforward. This module provides methods for doing just that.

Unicode strings are fully supported.

Basic usage
-----------

Before upgrading, generate a separate secret for your application once,
for example with ``secrets.token_hex(32)``. Store it securely and supply the
same value to all workers. Configure ``flash.secret`` before installing
:py:func:`~bottle_utils.flash.message_plugin` on your application::

    import os
    import bottle
    from bottle_utils.flash import message_plugin

    app = bottle.default_app()
    app.config['flash.secret'] = os.environ['FLASH_SECRET']
    app.install(message_plugin)

The plugin checks the key before handling each request. A missing key raises
``KeyError``. A blank key or a value other than bytes or UTF-8 encodable text
raises ``ValueError``. The old ``flash.SECRET`` constant has been removed.
Upgrade all workers together. Pending messages in old cookies are discarded
without deserialization.

This makes ``bottle.request.message`` object and ``bottle.response.flash()``
method available to all request handlers. To set a message, use
``response.flash()``::

    response.flash('This is my message')

To show the message in the interface, make the ``request.message`` object
available to your template's context and simply output it in your template::

    <p class="flash">{{ message }}</p>

How it works
------------

Flash accepts only ``str`` messages. It encodes the UTF-8 text with URL-safe
Base64 and signs the cookie with HMAC-SHA256. Signing does not encrypt the
message. Keep sensitive information out of Flash cookies.

The plugin verifies the cookie before the handler runs. Invalid cookies
produce an empty message and are scheduled for deletion. For valid cookies,
evaluating the :py:class:`~bottle_utils.lazy.Lazy` object schedules deletion.
Even looking up ``request.message`` can trigger evaluation in Bottle.

.. warning::

   There is no mechanism for automatically clearing messages if they are not
   consumed. Therefore, it is important to consume it at the very next step
   user takes in your app. Otherwise, the message may appear on an unexpected
   page at unexpected time, taken out of context, and confuse the user.

Functions and plugins
---------------------

.. automodule:: bottle_utils.flash
   :members:
   :exclude-members: get_message

   .. autofunction:: get_message()
