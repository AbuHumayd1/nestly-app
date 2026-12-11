import pytest
from django.core.cache import caches

@pytest.fixture(autouse=True)
def isolate_public_catalogue_cache():
    caches["public_catalogue"].clear()
    yield
    caches["public_catalogue"].clear()
