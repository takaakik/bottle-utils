import re
from decimal import Decimal as _Decimal
from math import isnan as _isnan

import dateutil.parser

from ._messages import _message as _
from .exceptions import ValidationError


class Validator(object):
    """Base class for callable validators.

    Override ``validate()``. Declare default message templates in a class
    dictionary named ``messages``. Pass ``messages`` to the constructor to
    override individual keys on the instance. Attach an instance to a field
    so its messages are available when the field renders an error.
    """

    #: Mapping from error keys to human-readable message templates.
    messages = {}

    def __init__(self, messages={}):
        # Make sure the defaults are copied so updating the messages attribute
        # doesn't affect the class' version or any other instances.
        self.messages = self.messages.copy()
        self.messages.update(messages)

    def __call__(self, data):
        self.validate(data)

    def validate(self, data):
        """Check a parsed value and raise
        :class:`bottle_utils.form.exceptions.ValidationError` with a message
        key and optional formatting parameters on failure. Return normally
        on success. Returning ``False`` does not report a failure.

        The base implementation raises ``NotImplementedError``.
        """
        raise NotImplementedError()


class Required(Validator):
    """Reject falsy values and strings containing only whitespace.

    This includes ``None``, empty containers, numeric zero and ``False``.
    The string ``'0'`` passes until converted to a number. The ``required``
    message receives a translated empty-value label as ``{value}``.
    """

    messages = {
        'required': _('This field is required'),
    }

    def validate(self, data):
        """Raise ``ValidationError`` with key ``required`` for absent or blank data."""
        if not data or isinstance(data, str) and not data.strip():
            # Translator, represents empty field's value
            raise ValidationError('required', {'value': _('(empty)')})


class DateValidator(Validator):
    """Check date or date-time text with ``dateutil.parser.parse``.

    The parser accepts multiple formats. Its ``TypeError``, ``ValueError``
    and ``OverflowError`` become validation errors with key ``date``.
    The template can use ``{value}`` and ``{exc}``. No parsed date is returned.
    """
    messages = {
        'date': _('{value} does not look like a valid date'),
    }

    def validate(self, value):
        """Check the input and raise ``ValidationError`` with key ``date`` on parse failure."""
        try:
            dateutil.parser.parse(value)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValidationError('date', {'value': value, 'exc': str(exc)})


class InRangeValidator(Validator):
    """Check comparable values against inclusive ``min_value`` and ``max_value``.

    Omit either bound with ``None``. Missing input always passes. With
    neither bound, even NaN passes. With either bound, float and Decimal
    NaNs fail with key ``nan``. Infinities follow ordinary comparisons.
    Incompatible comparisons can raise ``TypeError``.

    The keys ``min_val`` and ``max_val`` supply ``{min}`` and ``{max}``
    respectively. All three errors supply ``{value}``.
    """

    messages = {
        'min_val': _('{value} is too small'),
        'max_val': _('{value} is too large'),
        'nan': _('{value} is not a valid number'),
    }

    def __init__(self, min_value=None, max_value=None, **kwargs):
        self.min_value = min_value
        self.max_value = max_value
        super(InRangeValidator, self).__init__(**kwargs)

    def validate(self, value):
        """Raise ``ValidationError`` for a bounded NaN or a violated limit."""
        if value is None or (self.min_value is None and self.max_value is None):
            return
        if ((isinstance(value, float) and _isnan(value)) or
                (isinstance(value, _Decimal) and value.is_nan())):
            raise ValidationError('nan', {'value': value})
        if self.min_value is not None and self.min_value > value:
            raise ValidationError(
                'min_val', {'value': value, 'min': self.min_value})
        if self.max_value is not None and self.max_value < value:
            raise ValidationError(
                'max_val', {'value': value, 'max': self.max_value})


class LengthValidator(Validator):
    """Check inclusive ``min_len`` and ``max_len`` bounds using ``len()``.

    Omitted bounds are ignored. Falsy values, including empty strings,
    pass even with a positive minimum. Add ``Required()`` to reject them.
    For strings, length counts Unicode code points, including combining
    marks. A truthy value without a length can raise ``TypeError``.

    The ``min_len`` and ``max_len`` messages receive ``{value}`` and the
    violated bound as ``{len}``.
    """

    messages = {
        'min_len': _('Must be at least {len} long'),
        'max_len': _('Must not be longer than {len}'),
    }

    def __init__(self, min_len=None, max_len=None, **kwargs):
        self.min_len = min_len
        self.max_len = max_len
        super(LengthValidator, self).__init__(**kwargs)

    def validate(self, value):
        """Skip falsy input and raise ``ValidationError`` for a length outside the bounds."""
        if not value:
            return
        if self.min_len is not None and len(value) < self.min_len:
            raise ValidationError(
                'min_len', {'value': value, 'len': self.min_len})
        if self.max_len is not None and len(value) > self.max_len:
            raise ValidationError(
                'max_len', {'value': value, 'len': self.max_len})



class RegexValidator(Validator):
    """Match the entire text against a regular expression.

    Pass a string or compiled pattern to ``pattern``. Construction calls
    ``re.compile(pattern, flags)`` so invalid patterns fail immediately
    and compiled patterns require zero flags.

    ``None`` and empty strings pass. Add ``Required()`` to reject blank
    input. Override the ``regex`` message with ``messages``. The default
    omits the input, but custom templates can use ``{value}``.
    """

    messages = {
        'regex': _('Invalid format'),
    }

    def __init__(self, pattern, flags=0, **kwargs):
        self.pattern = re.compile(pattern, flags)
        super().__init__(**kwargs)

    def validate(self, value):
        """Raise ``ValidationError`` with key ``regex`` on a mismatch."""
        if value is None or value == '':
            return
        if self.pattern.fullmatch(value) is None:
            raise ValidationError('regex', {'value': value})
