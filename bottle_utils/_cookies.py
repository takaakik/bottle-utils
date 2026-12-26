_BOOLEAN_VALUES = {
    'true': True, 'yes': True, 'on': True, '1': True,
    'false': False, 'no': False, 'off': False, '0': False,
}


def _secret_bytes(value, key):
    """Validate a cookie secret and return its bytes without trimming it."""
    if not isinstance(value, (str, bytes)) or not value.strip():
        raise ValueError(f'{key} must be a non-blank str or bytes')
    if isinstance(value, bytes):
        return value
    try:
        return value.encode('utf-8')
    except UnicodeEncodeError:
        pass
    # Raise outside the handler so the original exception cannot retain the key.
    raise ValueError(f'{key} must be UTF-8 encodable')


def _cookie_bool(value, key):
    if isinstance(value, str):
        value = _BOOLEAN_VALUES.get(value.strip().lower())
    if not isinstance(value, bool):
        raise ValueError('{} must be a boolean'.format(key))
    return value


def _cookie_flags(conf, prefix, *, httponly, samesite):
    """Build cookie flags in validation order, leaving path handling to callers."""
    options = {}
    for name, default in (('secure', False), ('httponly', httponly)):
        key = prefix + '.' + name
        if _cookie_bool(conf[key] if key in conf else default, key):
            options[name] = True

    # Passing None to Bottle would explicitly set SameSite=None.
    key = prefix + '.samesite'
    value = conf[key] if key in conf else samesite
    if value is not None:
        if not isinstance(value, str):
            raise ValueError(f'{key} must be a string or None')
        value = value.strip().lower()
        if value not in ('lax', 'strict', 'none'):
            raise ValueError(f'{key} must be Lax, Strict or None')
        if value == 'none' and not options.get('secure'):
            raise ValueError(f'{key}=None requires {prefix}.secure=True')
        options['samesite'] = value
    return options
