import json,uuid
from collections import deque
from pathlib import Path
from locust import HttpUser,task,between
fixtures=deque(json.loads(Path("checkout-fixtures.json").read_text()))
class CheckoutUser(HttpUser):
    wait_time=between(2,5)
    def on_start(self):
        self.fixture=fixtures.popleft()
        self.client.cookies.set("sessionid",self.fixture["session"])
        self.client.cookies.set("csrftoken",self.fixture["csrf"])
        self.headers={"X-CSRFToken":self.fixture["csrf"]}
    def on_stop(self):
        if hasattr(self,"fixture"):
            fixtures.append(self.fixture)
    @task
    def checkout(self):
        payload={"campus":"checkout-load","idempotency_key":str(uuid.uuid4()),"lines":[{"product":self.fixture["product"],"quantity":1}]}
        with self.client.post("/api/v1/orders/",json=payload,headers=self.headers,name="checkout",catch_response=True) as r:
            if r.status_code!=201:
                r.failure(f"Checkout status {r.status_code}")
                return
            data=r.json()
            if data["total_kobo"]!=125000 or data["state"]!="pending":
                r.failure("Incorrect order snapshot")
                return
        oid=data["id"]
        with self.client.post("/api/v1/orders/",json=payload,headers=self.headers,name="checkout replay",catch_response=True) as r:
            if r.status_code!=200 or r.json().get("id")!=oid:
                r.failure("Idempotency failure")
        with self.client.post(f"/api/v1/orders/{oid}/",json={},headers=self.headers,name="cancel",catch_response=True) as r:
            if r.status_code!=200 or r.json().get("state")!="cancelled":
                r.failure("Cancellation failure")
