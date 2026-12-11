from locust import HttpUser, task, between

class FoundationUser(HttpUser):
    wait_time = between(1, 3)
    @task(3)
    def live(self):
        self.client.get("/health/live/")
    @task(1)
    def ready(self):
        self.client.get("/health/ready/")
