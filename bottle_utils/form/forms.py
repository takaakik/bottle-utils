from collections import OrderedDict

from bottle import FormsDict, MultiDict

from ._messages import _message as _
from .fields import DormantField, Field, ErrorMixin, MultiValueField
from .exceptions import ValidationError


class Form(ErrorMixin):
    """Subclass ``Form`` with concrete fields and validator instances. Optional
    processors use the field name prefixed with ``preprocess_`` or
    ``postprocess_``::

        from bottle_utils.form import Form, Required, StringField

        class NewForm(Form):
            name = StringField('Name', validators=[Required()])

            def preprocess_name(self, value):
                return value.strip() if value is not None else ''

            def postprocess_name(self, value):
                return value.upper()

        form = NewForm({'name': ' Ada '})
        assert form.is_valid()
        assert form.processed_data == {'name': 'ADA'}

    A preprocessor receives the bound value before field parsing.
    A postprocessor receives the parsed value after all field validators pass.
    Either processor may raise ``ValidationError`` to report an error on that field.
    The postprocessor's return value goes into ``processed_data``.
    """

    ValidationError = ValidationError

    #: Prefix to use for looking up preprocessors
    _pre_processor_prefix = 'preprocess_'

    #: Prefix to use for looking up postprocessors
    _post_processor_prefix = 'postprocess_'

    # Translators, used as generic error message in forms
    generic_error = _('Form contains invalid data.')
    messages = {}

    def __init__(self, data=None, messages={}):
        """Construct the fields and optionally bind input.

        :param data: Mapping read with ``get()``. Omitting it or passing
            ``None`` leaves the fields unbound. An empty mapping binds
            single-value fields to ``None``. A ``MultiValueField`` uses ``getall()``
            on Bottle multidicts and binds missing input as ``[]``. Bottle ``FormsDict`` inputs with
            ``recode_unicode`` enabled are decoded before lookup using
            their ``input_encoding``. Explicitly decoded inputs pass through.
        :raises UnicodeError: If any key or value fails to decode, including
            unused input. This happens before field validation.
        :raises LookupError: If decoding requires an unknown encoding.
        :param messages: Overrides for form-level message templates.
        """
        self._has_error = False
        self._error = None
        self.processed_data = {}
        self.messages = self.messages.copy()
        self.messages.update(messages)
        self._bind(data)

    def _bind(self, data):
        """Binds field names and values to the field instances."""
        if isinstance(data, FormsDict) and data.recode_unicode:
            data = data.decode()
        for field_name, dormant_field in self.fields.items():
            field_instance = dormant_field.bind(field_name)
            setattr(self, field_name, field_instance)
            if data is not None:
                if isinstance(field_instance, MultiValueField) and isinstance(data, MultiDict):
                    value = data.getall(field_name)
                else:
                    value = data.get(field_name)
                field_instance.bind_value(value)

    @property
    def field_errors(self):
        """
        Dictionary of message definitions for each field, including valid
        fields. Use ``field.error`` for the current validation error.
        The inner dictionaries are shared with each field's ``messages``.
        """
        messages = {}
        for field_name, field in self.fields.items():
            messages[field_name] = field.messages
        return messages

    #: Alias for :py:attr:`~field_errors` retained for
    # backwards-compatibility
    field_messages = field_errors

    @property
    def fields(self):
        """
        Dictionary of all the fields found on the form instance.  The return
        value is never cached so dynamically adding new fields to the form is
        allowed.
        """
        types = (Field, DormantField)
        is_form_field = lambda name: isinstance(getattr(self, name), types)
        ignored_attrs = ['fields', 'field_messages', 'field_errors']
        pairs = [(name, getattr(self, name)) for name in dir(self)
                 if name not in ignored_attrs and is_form_field(name)]
        return OrderedDict(sorted(pairs, key=lambda x: x[1]._order))

    def _add_error(self, field, error):
        # if the error is from one of the processors, bind it to the field too
        field._error = error
        self._has_error = True

    def _run_processor(self, prefix, field_name, value):
        processor_name = prefix + field_name
        processor = getattr(self, processor_name, None)
        if callable(processor):
            return processor(value)
        return value

    def is_valid(self):
        """Return a boolean for a fresh validation pass.

        Clear all form and field errors and empty the existing ``processed_data``
        dictionary in place. Reset each field's working value from its raw
        value. For each field in order, preprocess, parse, run validators,
        postprocess and store the result. A field failure skips the remaining
        steps for that field. Other fields still run.

        Call ``validate()`` only when every field succeeds. A form-level error
        leaves all successful field results in the dictionary.
        """
        self._has_error = False
        self._error = None
        self.processed_data.clear()
        fields = self.fields
        for field in fields.values():
            field._error = None
            field.processed_value = field.value

        for field_name, field in fields.items():
            # run pre-processor on value, if defined
            try:
                field.processed_value = self._run_processor(
                    self._pre_processor_prefix,
                    field_name,
                    field.value
                )
            except ValidationError as exc:
                self._add_error(field, exc)
                continue
            # perform individual field validation
            if not field.is_valid():
                self._has_error = True
                continue
            # run post-processor on processed value, if defined
            try:
                field.processed_value = self._run_processor(
                    self._post_processor_prefix,
                    field_name,
                    field.processed_value
                )
            except ValidationError as exc:
                self._add_error(field, exc)
                continue
            # if field level validations passed, add the value to a dictionary
            # holding validated / processed data
            self.processed_data[field_name] = field.processed_value

        # run form level validation only if there were no field errors detected
        if not self._has_error:
            try:
                self.validate()
            except ValidationError as exc:
                exc.is_form = True
                self._add_error(self, exc)

        return not self._has_error

    def validate(self):
        """Override to check relationships between processed fields.

        Raise ``ValidationError`` with a form message key on failure.
        The default implementation does nothing. Return values are ignored.
        """
        pass
