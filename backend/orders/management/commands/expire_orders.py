from django.core.management.base import BaseCommand
from django.utils import timezone
from orders.models import Order
from orders.services import expire_one
class Command(BaseCommand):
    help="Release expired unpaid stock reservations; safe to rerun."
    def handle(self,*args,**options):
        count=0
        while True:
            ids=list(Order.objects.filter(state=Order.State.PENDING,expires_at__lte=timezone.now()).order_by("expires_at","pk").values_list("pk",flat=True)[:200])
            if not ids:
                break
            for pk in ids:
                count+=int(expire_one(pk))
        self.stdout.write(f"Expired {count} orders")
