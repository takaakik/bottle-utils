def _secret_bytes(value, key):
    """Validate a cookie secret and return its bytes without trimming it."""
    if not isinstance(value, (str, bytes)) or not value.strip():
        raise ValueError(f'{key} must be a non-blank str or bytes')
    if isinstance(value, bytes):
        return value
    try:
        return value.encode('utf-8')
    except UnicodeEncodeError:
        raise ValueError(f'{key} must be UTF-8 encodable') from None
