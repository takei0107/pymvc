import secrets


def generate_random_hex_str(nbytes=32) -> str:
    """return str, length is nbytes * 2"""
    return secrets.token_hex(nbytes)
