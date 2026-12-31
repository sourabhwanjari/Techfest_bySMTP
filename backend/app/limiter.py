"""
Shared rate limiter instance using slowapi.

Keeping it in its own module lets routes decorate endpoints cleanly
without circular imports with main.py.
"""

from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)
