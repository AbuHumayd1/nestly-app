from locust import HttpUser, task, between
class MarketplaceUser(HttpUser):
    wait_time=between(2,5)
    @task(6)
    def products(self):
        with self.client.get("/api/v1/campuses/load-test/products/?category=eats",name="catalogue",catch_response=True) as r:
            if r.status_code==200 and not r.json().get("results"):
                r.failure("Synthetic catalogue empty")
    @task(2)
    def search(self):
        self.client.get("/api/v1/campuses/load-test/products/?q=Rice",name="search")
    @task(1)
    def merchants(self):
        self.client.get("/api/v1/campuses/load-test/merchants/",name="merchants")
