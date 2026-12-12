from threading import Lock
from django.core.cache import caches
from django.db import transaction

def invalidate_public_catalogue():
    # Immediately invalidate this process; repeat after commit in case of
    # concurrent readers during a transaction. Other workers expire within 2s.
    caches["public_catalogue"].clear()
    transaction.on_commit(lambda: caches["public_catalogue"].clear())

# Bounded per-process stripes prevent an anonymous cold-cache burst from
# repeating the same database projection on every request. No private data or
# request-specific URLs enter the cache. Other workers retain the existing TTL.
_fill_locks=tuple(Lock() for _ in range(64))
def public_fill_lock(key):
    return _fill_locks[int(key[:2],16)%len(_fill_locks)]
