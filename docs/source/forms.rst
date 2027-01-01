Form handling and validation (``bottle_utils.form``)
====================================================

Validation without a request
----------------------------

A plain dictionary works without a running Bottle application. This
example uses field processors and a custom validator. Import validators
explicitly, including ``LengthValidator`` when needed.

.. code-block:: python

    from bottle_utils.form import Form, Required, StringField, ValidationError, Validator

    class StartsWithLetter(Validator):
        messages = {'initial': 'Start with a letter.'}

        def validate(self, value):
            if value and not value[0].isalpha():
                raise ValidationError('initial')

    class CodeForm(Form):
        code = StringField('Code', validators=[Required(), StartsWithLetter()],
                           messages={'required': 'Enter a code.'})

        def preprocess_code(self, value):
            return value.strip() if value is not None else ''

        def postprocess_code(self, value):
            return value.upper()

    form = CodeForm({'code': ' 123 '})
    assert not form.is_valid()
    assert form.code.error == 'Start with a letter.'
    form.code.bind_value(' ab ')
    assert form.is_valid()
    assert form.code.value == ' ab '
    assert form.processed_data == {'code': 'AB'}

How a validation pass works
---------------------------

Declare fields on the form class without a ``name`` keyword. Each instance
gets its own fields. For single-value fields, a mapping binds ``data.get(field_name)`` to
both ``field.value`` and ``field.processed_value``. A missing key binds
``None``. Constructing the form without data leaves fields unbound for
initial display. Changing the original mapping does not rebind a field.
Field construction evaluates a callable ``value`` once.
Binding replaces the initial value even when the key is missing.
For a checkbox, ``BooleanField(default=True)`` sets the initial checked
state only. A missing checkbox on submission binds as unchecked.
Use the request method to decide when to validate. An unbound form
can pass validation using its initial values.

Each ``form.is_valid()`` clears previous errors, empties the same
``processed_data`` dictionary and resets working values from raw input.
For each field in declaration order, the form:

1. Calls ``preprocess_<name>`` if present, starting from ``field.value``.
2. Calls ``Field.parse()`` on the working value.
3. Runs validators in order against the parsed value.
4. Calls ``postprocess_<name>`` if present.
5. Stores the successful result in ``processed_data`` under the field name.

For example, a numeric preprocessor sees ``''`` for an empty text input
and ``None`` for a missing key. If it returns either value, the parser
passes ``None`` to the validators. A successful postprocessor can replace
that ``None`` with an application-specific result. Each new validation
pass starts from the raw input again. Handle ``None`` explicitly in
custom code where appropriate. An unexpected ``TypeError`` in a validator
or processor propagates to the caller.

A conversion ``ValueError`` becomes a field error with key ``generic``.
A ``ValidationError`` from a processor or validator stops that field.
Other fields still run. Only if every field passes does ``Form.validate()``
run once to check relationships between fields. The booking example
below shows how to reject multiple seats without a group booking.

Check the boolean result before accepting the form. On failure,
``processed_data`` still contains successful fields, even all fields if
only the form-level check failed. Use ``form.processed_data.copy()``
to keep a snapshot before another pass. Binding a replacement clears
that field's error immediately. Run ``form.is_valid()`` again to refresh
the form error and results. Standalone ``field.is_valid()`` starts from
``processed_value``, so bind fresh input before validating it independently.

Messages and translations
-------------------------

Read ``field.error`` for a field failure and ``form.error`` for a failure
raised by ``Form.validate()``. Either can be empty while the other has a
message. Built-in messages resolve lazily against the current request's
translator and use English when no translator is configured. Evaluate
them while that request is active. Plain custom strings are used as
supplied. See :doc:`i18n` for lazy translations.

When a form binds a field declaration, the field copies the ordered
``validators`` sequence (including a tuple) into its own list. Editing
the original sequence affects only future bindings. Editing a field's
list affects only that field and does not refresh its message templates.
The validator objects themselves can be shared across forms. Avoid storing
per-submission state on a custom validator. Use a reusable sequence because
a generator is consumed on the first binding.

A validator instance can override its class templates with ``messages``.
Field construction merges validator templates in order over the field's
defaults, then applies field-level overrides. Form-level overrides are
separate. Raise ``ValidationError`` with a key and optional named format
parameters. A missing message uses the generic fallback. For example,
``IntegerField(messages={'generic': 'Enter a whole number.'})`` customizes
conversion failures. Keep placeholders consistent with each error's
parameters and escape rendered messages as ordinary text.

A form with GET and POST
------------------------

Set the ``CSRF_SECRET`` environment variable to a private, persistent random
secret shared by the application's workers (see :doc:`csrf`). Save this
example as ``sample.py`` and run ``python sample.py``. The form uses the
built-in English messages without a translation plugin.

.. code-block:: python

    import os
    from bottle import Bottle, request, template
    from bottle_utils.csrf import csrf_protect, csrf_token
    from bottle_utils.form import (
        BooleanField, Form, IntegerField, InRangeValidator, LengthValidator,
        Required, StringField, ValidationError,
    )
    from bottle_utils.html import form as form_tag

    app = Bottle()
    app.config['csrf.secret'] = os.environ['CSRF_SECRET']

    class SampleForm(Form):
        name = StringField(validators=[Required(), LengthValidator(2, 30)])
        seats = IntegerField(validators=[Required(), InRangeValidator(1, 6)])
        group = BooleanField()
        messages = {'group': 'Select group booking for multiple seats.'}

        def validate(self):
            if self.processed_data['seats'] > 1 and not self.processed_data['group']:
                raise ValidationError('group')

    def render(form):
        return template("""
            {{!opening}}
            <p>{{form.error}}</p>
            <label>Name <input name="name" value="{{form.name.value or ''}}"></label>
            <span>{{form.name.error}}</span>
            <label>Seats <input name="seats" value="{{form.seats.value or ''}}"></label>
            <span>{{form.seats.error}}</span>
            <label><input type="checkbox" name="group"
                {{'checked' if form.group.checked else ''}}> Group booking</label>
            <button>Submit</button>
            </form>
        """, form=form, opening=form_tag(method='POST', action='/', csrf=True))

    @app.get('/')
    @csrf_token
    def show():
        return render(SampleForm())

    @app.post('/')
    @csrf_protect
    def submit():
        form = SampleForm(request.forms)
        if not form.is_valid():
            return render(form)
        return template('<p>{{name}} booked {{seats}} seat(s).</p>',
                        **form.processed_data)

    if __name__ == '__main__':
        app.run()

SimpleTemplate escapes values and errors in ``{{...}}`` expressions. Only the
trusted opening tag generated by the helper uses raw output. The helper's
``csrf=True`` inserts a hidden token. The GET decorator supplies the token,
and the POST decorator verifies it against the cookie before validation.

Checking text with regular expressions
--------------------------------------

``RegexValidator`` compiles the pattern when constructed and uses
``Pattern.fullmatch()`` to check the entire string. It skips ``None`` and
``''`` and preserves whitespace. Use ``Required()`` to reject missing,
empty or whitespace-only input.

.. code-block:: python

    from bottle_utils.form import (
        Form, LengthValidator, PasswordField, RegexValidator, Required, StringField,
    )

    class SignupForm(Form):
        username = StringField(validators=[
            Required(),
            LengthValidator(3, 32),
            RegexValidator(
                r'[A-Za-z][A-Za-z0-9_]*',
                messages={'regex': 'Start with a letter and use only ASCII letters, digits or underscores.'},
            ),
        ])
        password = PasswordField(validators=[
            Required(),
            LengthValidator(15, 128),
            RegexValidator(r'[^\r\n]+'),
        ])

The password example rejects line breaks while allowing spaces and Unicode.
The default ``regex`` message is translated when displayed and falls back to
``Invalid format``. Avoid ``{value}`` in custom messages for sensitive fields.

For case-insensitive matching, use ``RegexValidator('yes', flags=re.IGNORECASE)``
after importing ``re``. A compiled pattern such as ``re.compile('yes', re.I)``
also works. Set flags when compiling it. Invalid patterns raise an exception
during construction.

.. warning::

   Patterns with nested repetition such as ``(a+)+`` can cause excessive
   backtracking and regular expression denial of service (ReDoS). Choose
   trusted, simple patterns and put ``LengthValidator(max_len=...)`` before
   ``RegexValidator`` so oversized input fails before matching. A length
   limit alone cannot make a costly pattern safe. There is no match timeout.
   See the `OWASP guide to ReDoS
   <https://community.owasp.org/attacks/Regular_expression_Denial_of_Service_-_ReDoS>`_.

Japanese validation errors
--------------------------

Save this example as ``signup.py`` after installing ``bottle-utils``. Run
``python signup.py`` and open ``http://127.0.0.1:8080/ja/``. Submit an
empty value for ``この項目は必須です。``, or enter ``abc!`` for
``入力形式が正しくありません。``. A name such as ``taro_1`` passes.

.. code-block:: python

    from importlib.resources import files

    from bottle import Bottle, request, run, template
    from bottle_utils.form import Form, RegexValidator, Required, StringField
    from bottle_utils.i18n import I18NPlugin

    class Signup(Form):
        username = StringField(validators=[
            Required(), RegexValidator(r'[a-z][a-z0-9_]{2,31}'),
        ])

    app = Bottle()

    @app.route('/', method=['GET', 'POST'])
    def signup():
        message = ''
        if request.method == 'POST':
            form = Signup(request.forms)
            message = 'OK' if form.is_valid() else str(form.username.error)
        return template("""
            <meta charset="utf-8">
            <form method="post">
              <label>ユーザー名 <input name="username"></label>
              <button>確認</button>
            </form>
            <p>{{message}}</p>
        """, message=message)

    wsgi_app = I18NPlugin(
        app, [('ja', '日本語')], 'ja',
        locale_dir=str(files('bottle_utils').joinpath('locale')),
        domain='bottle_utils',
    )

    if __name__ == '__main__':
        run(app=wsgi_app, host='127.0.0.1', port=8080)

The catalog is opt-in. Without a request translator the standard messages
remain in English. Read errors during the request so lazy messages use its
language. See :ref:`form-catalogs` to keep your own translations.

Binding text and files
----------------------

Pass ``request.forms``, ``request.POST`` or ``request.query`` directly.
Before looking up field names, the form calls Bottle's ``FormsDict.decode()``
when ``recode_unicode`` is true. This decodes URL-encoded keys and values
using the mapping's ``input_encoding`` (UTF-8 by default). The copy keeps
all values for repeated keys and leaves the original mapping untouched.
Multipart input and the result of an explicit ``request.forms.decode()``
have the flag set to false and pass through unchanged. Plain dictionaries
and ordinary ``MultiDict`` instances also pass through unchanged.

For example, these two handlers accept the same valid form text. The
second explicitly decodes the input. The form skips a second conversion.

.. code-block:: python

    from bottle import Bottle, request
    from bottle_utils.form import Form, StringField

    app = Bottle()

    class SampleForm(Form):
        title = StringField()

    @app.post('/auto')
    def automatic():
        form = SampleForm(request.forms)
        return dict(valid=form.is_valid(), title=form.title.value)

    @app.post('/explicit')
    def explicit():
        form = SampleForm(request.forms.decode())
        return dict(valid=form.is_valid(), title=form.title.value)

Decoding a raw mapping runs once per form construction. To share the result
among several forms, decode once and pass the copy to each form.
``MultiValueField`` collects all values for its key in order after decoding.
Ordinary fields take the last value. File uploads keep their identity and
decoding does not read or close their streams.

For URL-encoded bodies, do not rely on a charset in the HTTP header to
change ``input_encoding``. For a known alternative encoding, pass
``request.forms.decode('latin-1')``. An unknown encoding can raise
``LookupError``. Check the encoding configuration in that case.

A manually created ``FormsDict`` defaults to ``recode_unicode=True``.
For already decoded text, use a plain dictionary or set
``data.recode_unicode = False`` before passing it to the form.
Otherwise already decoded text can raise ``UnicodeEncodeError`` or change
silently (for example, ``'Ã©'`` can become ``'é'``). No encoding is guessed.

Avoid ``request.params`` with multipart bodies. Bottle combines raw query
values and decoded form text under a single true flag, which can corrupt
text or raise a Unicode error. Read ``request.query.decode()`` and
``request.forms`` separately and select the desired values explicitly.

``LengthValidator`` counts Python string code points, so a base character
and a combining mark count as two.

Handling malformed input
~~~~~~~~~~~~~~~~~~~~~~~~

When a form decodes a raw mapping, any invalid key or value raises
``UnicodeError`` during construction, even for unused keys and earlier
values of a repeated key. No field error is generated. Parsing a field
and running validators happen later, during ``is_valid()``.

The application decides how to respond. For a UTF-8 endpoint, limit the
HTTP 400 conversion to reading and decoding request data. Bottle parses
multipart headers and text when the application first reads form data,
which can fail before a form exists. This example accepts both URL-encoded
and multipart submissions and leaves existing HTTP errors intact.

.. code-block:: python

    from bottle import Bottle, abort, request
    from bottle_utils.form import Form, Required, StringField

    app = Bottle()

    class SampleForm(Form):
        title = StringField(validators=[Required()])

    @app.post('/')
    def submit():
        try:
            data = request.POST
            if data.recode_unicode:
                data = data.decode()
        except UnicodeDecodeError:
            abort(400, 'Invalid form encoding')

        form = SampleForm(data)
        return dict(valid=form.is_valid(), data=form.processed_data)

This catches byte decoding failures at that boundary only. It leaves
encoding configuration errors, ``UnicodeEncodeError`` and exceptions in
application code visible. Bottle can also reject malformed multipart
structure with its own HTTP 400.

With ``@csrf_protect``, a missing or invalid cookie can trigger HTTP 403
before parsing. With a valid cookie, the decorator reads ``request.forms``
before calling the handler. A missing or mismatched form token then
triggers HTTP 403 before the handler decodes URL-encoded fields. Multipart
parsing can fail during that earlier read, outside the handler's
``try`` block. If needed, handle input decoding failures at the first
read in the application, keeping CSRF checks in place. Do not catch
Unicode errors around the entire protected handler.

File uploads
~~~~~~~~~~~~

Use ``enctype="multipart/form-data"`` for uploads. Bottle provides three
views of the submitted data:

* ``request.forms`` contains text fields.
* ``request.files`` contains ``FileUpload`` objects.
* ``request.POST`` combines both. Use ``UploadForm(request.POST)`` for a
  multipart form with a ``StringField`` and a ``FileField``.

``FileField`` passes the input through. A missing part gives ``None``; an
empty part with an empty filename can arrive as an empty string. Both
fail ``Required()``. A named zero-byte upload passes that check. Read the
contents from ``upload.file``. Bottle exposes the submitted name as
``upload.raw_filename`` and a sanitized name as ``upload.filename``.
Validate file content and choose a safe storage location separately.

The following in-process example uses WebTest from the test dependency
group. The client submits a multipart form with a CSRF token. The test
key lasts for this example only. Use a persistent secret in deployment.
This example checks binding only and does not store the file.

.. code-block:: python

    import secrets
    from bottle import Bottle, request
    from webtest import TestApp
    from bottle_utils.csrf import csrf_protect, csrf_token
    from bottle_utils.form import FileField, Form, Required, StringField

    class UploadForm(Form):
        title = StringField(validators=[Required()])
        attachment = FileField(validators=[Required()])

    app = Bottle()
    app.config['csrf.secret'] = secrets.token_hex(32)

    @app.get('/')
    @csrf_token
    def token():
        return request.csrf_token

    @app.post('/')
    @csrf_protect
    def upload():
        form = UploadForm(request.POST)
        if not form.is_valid():
            return dict(valid=False)
        data = form.processed_data
        return dict(valid=True, title=data['title'], filename=data['attachment'].filename)

    client = TestApp(app)
    fields = {'title': '日本語 한국어 🙂', '_csrf_token': client.get('/').text}
    result = client.post('/', fields, upload_files=[('attachment', 'empty.txt', b'')])
    assert result.json == dict(valid=True, title=fields['title'], filename='empty.txt')

Treat both filename and content as external input. Do not trust a
sanitized filename to establish file type, uniqueness or permission to
write a path. Apply application-specific limits and content checks.

Checkbox groups and multiple selections
---------------------------------------

Use the same name for every checkbox in a group. A multiple select also
submits one value per selected option.

.. code-block:: html

    <form method="get">
      <label><input type="checkbox" name="topics" value="art" checked>Art</label>
      <label><input type="checkbox" name="topics" value="music" checked>Music</label>
      <select name="cities" multiple>
        <option selected>東京</option>
        <option selected>大阪</option>
      </select>
      <button>Filter</button>
    </form>

Bind the submitted query with ``Filters(request.query)``. For POST use
``Filters(request.forms)``. This example reproduces the initial selections.

.. code-block:: python

    from bottle import MultiDict
    from bottle_utils.form import Form, MultiValueField, Required

    class Filters(Form):
        topics = MultiValueField(validators=[Required()])
        cities = MultiValueField()

    data = MultiDict()
    data.append('topics', 'art')
    data.append('topics', 'music')
    data.append('cities', '東京')
    data.append('cities', '大阪')
    filters = Filters(data)
    assert filters.is_valid()
    assert filters.processed_data == {
        'topics': ['art', 'music'], 'cities': ['東京', '大阪'],
    }
    single = Filters({'topics': 'art'})
    assert single.is_valid()
    assert single.processed_data == {'topics': ['art'], 'cities': []}

``MultiValueField`` copies the list from Bottle's ``getall()`` or a list
in a plain dictionary. It preserves submission order, duplicates and empty
strings. The normal ``FormsDict`` decoding rules apply before collection.
In a plain dictionary, supply a list for several values. A missing key or
``None`` binds as ``[]``. Other non-list values, including a tuple, bind as
one item. An unchecked group sends no values, but a hidden input with the
same name and an empty value contributes ``''``.

Binding and parsing each make a shallow list copy. Items such as nested
lists are still shared. For initial display, use ``value=list`` to create
a fresh empty list per form. A preprocessor receives the field's own
``value`` before parsing. Return a new list if you transform it. In-place
edits change the input used on the next validation pass.

Each validator sees the whole parsed list once per pass unless an earlier
step fails. ``Required()`` rejects ``[]`` but accepts ``['']`` and ``[0]``.
``LengthValidator`` counts items, including duplicates, and skips empty
lists. Combine it with ``Required()`` for a positive minimum. Override
``min_len`` and ``max_len`` messages if the translation refers to characters.

Clients can submit values missing from the HTML options. To restrict
choices, check each item against the allowed values on the server.

.. code-block:: python

    from bottle_utils.form import Form, MultiValueField, Required, ValidationError, Validator

    class AllowedTopics(Validator):
        messages = {'topic': 'Choose art or music.'}

        def validate(self, values):
            if any(item not in ('art', 'music') for item in values):
                raise ValidationError('topic')

    class Topics(Form):
        topics = MultiValueField(validators=[Required(), AllowedTopics()])

    selected = Topics({'topics': ['music', 'art', 'music']})
    assert selected.is_valid()
    assert selected.processed_data['topics'] == ['music', 'art', 'music']
    rejected = Topics({'topics': ['art', 'unknown']})
    assert not rejected.is_valid()
    assert rejected.topics.error == 'Choose art or music.'

Field behavior
--------------

* Single-value fields use ``get()``, so the last submitted value wins
  for repeated names. Use ``MultiValueField`` to collect all values.
* ``Required()`` checks the parsed value. Numeric zero and ``False`` fail,
  while the string ``'0'`` passes in a text field. The same submitted
  ``'0'`` fails in a numeric field because parsing converts it to zero.
* ``IntegerField`` and ``FloatField`` convert missing input, ``None`` and
  the empty string ``''`` to ``None``. An empty submission keeps ``''`` in
  ``field.value``. Validators receive ``None``, and so does the postprocessor
  if validation succeeds. By default the result includes the key with
  value ``None``. Whitespace alone and malformed numbers still fail with
  ``generic``. Both ``'0'`` and ``False`` convert to numeric zero.
  ``Required()`` rejects zero and ``None``.
  Earlier versions rejected ``''`` during conversion. For required fields,
  customize ``required`` instead of ``generic`` for this case. For optional
  fields, check that custom validators, postprocessors and storage code
  accept ``None``.
* ``DateField`` validates the date and keeps the original string.
* ``SelectField`` compares the string representations of choice keys and
  submitted values. A submitted ``'1'`` matching key ``1`` remains a string.
  Use an empty string for a required placeholder. A key of ``None`` can
  also match the nonempty string ``'None'``.
  Each field copies a nonempty list of choices into a plain list at
  construction, including when the input is a list subclass. Editing the
  original list affects future bindings only. Pairs and labels are shared,
  so lazy labels stay unevaluated until used. Empty lists and ``None``
  yield an empty tuple. Tuples and other truthy non-list iterables are
  retained, so a mutable custom sequence or iterator can still be shared.
* ``form.field_errors`` and ``form.field_messages`` expose message definitions
  for all fields. Read ``field.error`` and ``form.error`` after validation
  for the current field and form-level messages.

The following declarations illustrate additional field types. An
``EmailField`` alone accepts arbitrary text. The date is checked but
keeps its spelling, and a numeric choice key matches submitted text.

.. code-block:: python

    from bottle_utils.form import (
        DateField, EmailField, FloatField, Form, InRangeValidator, SelectField,
    )

    class Entry(Form):
        contact = EmailField()
        day = DateField()
        score = FloatField(validators=[InRangeValidator(0, 10)])
        category = SelectField(choices=[(1, 'Standard'), (2, 'Other')])

    entry = Entry({'day': '2024-02-29', 'score': '0', 'category': '1'})
    assert entry.is_valid()
    assert entry.processed_data == {
        'contact': '', 'day': '2024-02-29', 'score': 0.0, 'category': '1',
    }
    entry.day.bind_value('2023-02-29')
    entry.score.bind_value('NaN')
    assert not entry.is_valid()
    assert entry.day.error and entry.score.error
    assert entry.processed_data == {'contact': '', 'category': '1'}

Validation
----------

.. autoclass:: bottle_utils.form.validators.Validator
   :members:

.. automodule:: bottle_utils.form.validators
   :members:
   :exclude-members: Validator

.. autoclass:: bottle_utils.form.exceptions.ValidationError
   :members:

Fields
------

.. autoclass:: bottle_utils.form.fields.DormantField
   :members:

.. autoclass:: bottle_utils.form.fields.Field
   :members:

.. automodule:: bottle_utils.form.fields
   :members:
   :exclude-members: DormantField, Field

Forms
-----

.. automodule:: bottle_utils.form.forms
   :members:

