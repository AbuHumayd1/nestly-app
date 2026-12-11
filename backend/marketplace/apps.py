from django.apps import AppConfig
from django.db.models.signals import post_save,post_delete

class MarketplaceConfig(AppConfig):
    name="marketplace"

    def ready(self):
        from campuses.models import Campus
        from .models import Merchant,Product
        from .cache import invalidate_public_catalogue
        def invalidate(sender,**kwargs):
            invalidate_public_catalogue()
        for model in (Campus,Merchant,Product):
            for signal in (post_save,post_delete):
                signal.connect(invalidate,sender=model,weak=False,dispatch_uid=f"public-catalogue-{model._meta.label}-{signal is post_save}")
