from ._messages import _message as _
from .exceptions import ValidationError
from .validators import DateValidator


class ErrorMixin(object):
    """
    Mixin class used to provide error rendering functionality.
    """

    @property
    def error(self):
        """Return the current message or an empty string if no error is set.

        Look up the error key in ``messages`` and format any parameters.
        A missing or empty message selects ``generic_error``. The result
        can be a lazy translation. A form reports only its own error here.
        """
        if not self._error:
            return ''
        message = self.messages.get(self._error.message)
        if not message:
            return self.generic_error
        if self._error.params:
            return message.format(**self._error.params)
        return message


class Ordered(object):
    #: Counter attribute holding the number of fields found on a form, used
    #: to assign indexes to individual fields, so their order can be kept
    _counter = 0

    def __init__(self):
        #: Assign index to the instantiated field and increment the shared
        #: counter, so the next field will get a higher index
        self._order = self._counter
        Ordered._counter += 1


class DormantField(Ordered):
    """Store a field declaration until a form instance supplies its name."""

    def __init__(self, field_cls, args, kwargs):
        super(DormantField, self).__init__()  # needed to apply ordering
        self.field_cls = field_cls
        self.args = args
        self.kwargs = kwargs

    def bind(self, name):
        """Construct a field with the given name and the stored arguments."""
        return self.field_cls(name=name, *self.args, **self.kwargs)


class Field(Ordered, ErrorMixin):
    """Base class for fields. Use a concrete subclass in a form.

    Declare a field without the ``name`` keyword to defer construction
    until the form binds its attribute name. For standalone use pass
    ``name`` explicitly and call ``bind_value()`` before validation.

    The optional ``label`` is display text. The initial ``value`` defaults to
    ``None``. A callable supplies its result as the initial value.
    Binding replaces it, including for missing keys. Supply ``validators``
    as an ordered sequence. Each field copies the sequence into its own
    list at construction. Validator instances can still be shared.
    Their messages override class defaults in order. The field's
    ``messages`` argument overrides both. Extra keywords go into ``options``.
    """

    ValidationError = ValidationError

    #: Field ID attribute prefix (this is prepended to the field name)
    _id_prefix = ''

    #: Generic error message to be used when no messages match the validation
    #: error.
    # Translators, used as generic error message in form fields, 'value' should
    # not be translated.
    generic_error = _('Invalid value for this field')
    #: Validation error messages.
    messages = {}
    #: Field markup type. This is arbitrary and normally used in the templates
    #: to differentiate between field types. It is up to the template author to
    #: decide how this should be treated.
    type = 'text'

    def __new__(cls, *args, **kwargs):
        if 'name' in kwargs:
            return super(Field, cls).__new__(cls)
        return DormantField(cls, args, kwargs)

    def __init__(self, label=None, validators=None, value=None, name=None,
                 messages={}, **options):
        super(Field, self).__init__()  # needed to apply ordering

        #: Field name
        self.name = name

        #: Field label
        self.label = label

        #: Field validators
        self.validators = list(validators or [])

        #: Raw value of the field
        self.value = value() if callable(value) else value

        #: Processed value of the field
        self.processed_value = None

        #: Whether value is bound to this field
        self.is_value_bound = False

        self._error = None

        #: Extra keyword argument passed to the constructor
        self.options = options

        # Copy the messages so that modifying them does not result in class'
        # ``messages`` attribute to be altered.
        self.messages = self.messages.copy()

        # Collect default messages from all validators into the messages dict
        for validator in self.validators:
            self.messages.update(validator.messages)

        # Update the messages dict with any user-supplied messages
        self.messages.update(messages)

    def bind_value(self, value):
        """
        Bind raw input to ``value`` and ``processed_value``, clear the previous
        field error and set ``is_value_bound`` to ``True``.
        """
        self._error = None
        self.value = value
        self.processed_value = value
        self.is_value_bound = True

    def is_valid(self):
        """
        Clear the previous error and return ``True`` if validation succeeds.
        Parse and validate ``processed_value``, which may already contain the
        result of a form preprocessor. The raw ``value`` remains unchanged.

        When parsing fails with ``ValueError`` exception, a 'generic' error is
        stored. The default message for this error is stored in the
        :py:attr:`~generic_error` property, and can be customized by passing
        a ``'generic'`` message as part of the ``messages`` constructor
        argument.
        """
        self._error = None
        try:
            self.processed_value = self.parse(self.processed_value)
        except ValueError as exc:
            self._error = ValidationError('generic',
                                          {'value': self.processed_value})
            return False

        for validate in self.validators:
            try:
                validate(self.processed_value)
            except ValidationError as exc:
                self._error = exc
                return False

        return True

    def parse(self, value):
        """Convert the current input, possibly supplied by a preprocessor.

        Override this method and raise ``ValueError`` for a conversion failure.
        The base implementation raises ``NotImplementedError``.
        """
        raise NotImplementedError()


class MultiValueField(Field):
    """Collect repeated inputs in submission order without converting items.

    Missing input and ``None`` bind as an empty list. Binding and parsing
    each copy the outer list, retaining its items. Any other input, including
    an empty string, becomes one item. Each validator receives the whole list.
    Use a custom validator to check each item or restrict allowed choices.
    """

    type = 'multiple'

    @staticmethod
    def _as_list(value):
        if value is None:
            return []
        if isinstance(value, list):
            return list(value)
        return [value]

    def bind_value(self, value):
        """Copy the list so binding never shares Bottle's internal storage."""
        super().bind_value(self._as_list(value))

    def parse(self, value):
        """Return a fresh list for validation and processing."""
        return self._as_list(value)


class StringField(Field):
    """Convert input with ``str()``, preserving whitespace and empty text.

    Missing input becomes ``''``. Decode byte strings before binding.
    Add a validator to reject empty text.

    :HTML input type: ``text``
    """

    def parse(self, value):
        """Return an empty string for ``None`` or the string form of the value."""
        if value is None:
            return ''
        return str(value)


class PasswordField(StringField):
    """Use string conversion and the ``password`` display type."""

    type = 'password'


class HiddenField(StringField):
    """Use string conversion and the ``hidden`` display type. Validate submitted values."""

    type = 'hidden'


class EmailField(StringField):
    """Use the same conversion and ``text`` display type as ``StringField``.

    This field performs no email address validation. Supply a validator
    for any address constraints required by your application.
    """
    pass


class TextAreaField(StringField):
    """Use string conversion and the ``textarea`` display type."""

    type = 'textarea'


class DateField(StringField):
    """Convert input to text and run DateValidator before other validators.

    A successful date remains a string. Missing input becomes empty text,
    which fails date validation even without ``Required()``.

    :HTML input type: ``text``
    """

    def __init__(self, label=None, validators=None, value=None, **options):
        validators = [DateValidator()] + list(validators or [])
        super(DateField, self).__init__(label,
                                        validators=validators,
                                        value=value,
                                        **options)


class FileField(Field):
    """Pass through a Bottle ``FileUpload`` or any other bound value.

    Missing input stays ``None`` and an empty string stays empty. No file
    type, name, content or size checks are performed.

    :HTML input type: ``file``
    """

    type = 'file'

    def parse(self, value):
        """Return the original object without reading or closing it."""
        return value


class IntegerField(Field):
    """Convert with ``int()``. Missing input, ``None`` and ``''`` yield ``None``.

    Whitespace alone fails conversion. Zero remains an integer.
    ``Required()`` rejects both ``None`` and zero.

    :HTML input type: ``text``
    """

    def parse(self, value):
        """Return an integer or ``None``. Raise ``ValueError`` if conversion fails."""
        if value is None or (isinstance(value, str) and value == ''):
            return None

        try:
            return int(value)
        except Exception:
            raise ValueError(_("Invalid value for an integer."))


class FloatField(Field):
    """Convert with ``float()``. Missing input, ``None`` and ``''`` yield ``None``.

    Whitespace alone fails conversion. Zero remains a float.
    ``Required()`` rejects both ``None`` and zero. The parser accepts NaN
    and infinities. Use appropriate validators to restrict the result.

    :HTML input type: ``text``
    """

    def parse(self, value):
        """Return a float or ``None``. Raise ``ValueError`` if conversion fails."""
        if value is None or (isinstance(value, str) and value == ''):
            return None

        try:
            return float(value)
        except Exception:
            raise ValueError(_("Invalid value for a float."))


class BooleanField(Field):
    """Field for working with boolean values.

    The ``value`` argument specifies the expected submitted value. When it is
    ``None``, the field expects ``'on'``, the standard value sent by a checked
    HTML checkbox without a value attribute. For example, pair
    ``news = BooleanField(default=True)`` with this SimpleTemplate markup::

        <input type="checkbox" name="news" {{'checked' if form.news.checked else ''}}>

    The ``default`` argument controls ``checked`` only before binding. After
    binding, a missing checkbox is false even when ``default=True``. Python
    booleans are used directly. For collections, the expected value must
    be present.

    The initial display defaults to unchecked. An empty string matches
    only an explicitly configured empty string for ordinary text input.
    Use strings, booleans or collections. A truthy non-iterable number
    can raise ``TypeError`` during membership testing.

    :HTML input type: ``checkbox``
    """

    type = 'checkbox'

    def __init__(self, label=None, validators=None, value=None, default=False,
                 **options):
        #: Default state of the field
        self.default = default
        #: Base value of the field against which bound value is checked
        self.expected_value = value
        super(BooleanField, self).__init__(label,
                                           validators=validators,
                                           value=value,
                                           **options)

    @property
    def checked(self):
        """Return the initial default before binding and the parsed raw value afterwards."""
        if not self.is_value_bound:
            return self.default
        # when value is bound to the field, it must match the expected value
        return self.parse(self.value)

    def parse(self, value):
        """Return a boolean using the configured expectation. Missing input is false."""
        if isinstance(value, bool):
            return value
        if value is None:
            return False
        expected = 'on' if self.expected_value is None else self.expected_value
        if not value or isinstance(value, str):
            return expected == value
        return expected in value


class SelectField(Field):
    """Supply ``choices`` as a sequence of (key, label) pairs.

    Each field takes a shallow copy of a nonempty list, keeping the
    original pairs and labels. Tuples are retained. Empty lists and
    ``None`` give an empty tuple.

    Keys are compared as strings. With no choices every input fails.
    An empty string needs a matching key. A ``None`` key matches both
    missing input and the literal string ``'None'``. Use an empty string
    key for a placeholder that should fail ``Required()``.

    :HTML input type: ``select``
    """

    type = 'select'

    def __init__(self, label=None, validators=None, value=None, choices=None,
                 **options):
        #: Iterable of value-label pairs of valid choices
        self.choices = choices or tuple()
        if isinstance(self.choices, list):
            self.choices = list(self.choices)
        super(SelectField, self).__init__(label,
                                          validators=validators,
                                          value=value,
                                          **options)

    def parse(self, value):
        """Return matching input as text, preserving a matched ``None``.
        Raise ``ValueError`` when no key matches.
        """
        chosen = str(value)
        for (candidate, label) in self.choices:
            if str(candidate) == chosen:
                return chosen if value is not None else value

        raise ValueError(_("This is not a valid choice."))
