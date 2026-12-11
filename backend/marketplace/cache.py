from django.core.cache import caches
from django.db import transaction

def invalidate_public_catalogue():
    # Immediately invalidate this process; repeat after commit in case of
    # concurrent readers during a transaction. Other workers expire within 2s.
    caches["public_catalogue"].clear()
    transaction.on_commit(lambda: caches["public_catalogue"].clear())
