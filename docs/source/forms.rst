Form handling and validation (``bottle_utils.form``)
====================================================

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

To correct an input, call ``field.bind_value(new_value)`` and then
``form.is_valid()``. Binding clears that field's error immediately. The next
form validation clears all errors and rebuilds ``processed_data`` in place.
Copy the dictionary first if you need to keep a previous result.

Each pass starts with the raw ``field.value``. The field's ``processed_value``
holds the intermediate results of preprocessing, parsing and postprocessing.
After validation, ``processed_data`` contains the successful fields from that
pass, even if the form is invalid. Check the return value of
``form.is_valid()`` before accepting the form as a whole.

.. automodule:: bottle_utils.form.forms
   :members:

