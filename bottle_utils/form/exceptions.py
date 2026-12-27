class ValidationError(Exception):
    """Signal a validation failure with a message key.

    Pass a key from the field or form's ``messages`` mapping as ``message``.
    Optional ``params`` supplies named values for ``str.format()``. For
    example, ``ValidationError('limit', {'max': 5})`` can use the template
    ``'Choose at most {max}'``. Keep placeholder names in sync with the
    parameters. ``is_form`` defaults to false. The form sets it to true
    when catching an error from its own ``validate()`` method.
    """

    def __init__(self, message, params=None, is_form=False):
        self.message = message
        self.params = params
        self.is_form = is_form
        super(ValidationError, self).__init__(message)
