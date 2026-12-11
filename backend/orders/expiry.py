import asyncio
import logging
from asgiref.sync import sync_to_async
from django.db import close_old_connections
from django.utils import timezone
from .models import Order
from .services import expire_one

log = logging.getLogger(__name__)

def sweep(limit=200):
    close_old_connections()
    try:
        ids = list(Order.objects.filter(state=Order.State.PENDING, expires_at__lte=timezone.now()).order_by("expires_at","pk").values_list("pk",flat=True)[:limit])
        return sum(expire_one(pk) for pk in ids)
    finally:
        close_old_connections()

async def expiry_loop(interval=30):
    while True:
        try:
            await sync_to_async(sweep, thread_sensitive=False)()
        except Exception:
            log.exception("Reservation expiry sweep failed")
        await asyncio.sleep(interval)

class ExpiryLifespan:
    """Run bounded sweeps while the ASGI service is alive; multiple workers are safe."""
    def __init__(self, app, enabled=True):
        self.app = app
        self.enabled = enabled
    async def __call__(self, scope, receive, send):
        if scope["type"] != "lifespan":
            return await self.app(scope, receive, send)
        task = None
        try:
            while True:
                event = await receive()
                if event["type"] == "lifespan.startup":
                    if self.enabled:
                        task = asyncio.create_task(expiry_loop())
                    await send({"type":"lifespan.startup.complete"})
                elif event["type"] == "lifespan.shutdown":
                    break
        finally:
            if task:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
        await send({"type":"lifespan.shutdown.complete"})
