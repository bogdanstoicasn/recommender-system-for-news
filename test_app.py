"""Verifica site-ul cu un Recombee fals: python test_app.py"""
from recombee_api_client.exceptions import ResponseException

import app as site


class FakeRecombee:
    def __init__(self):
        self.users, self.views, self.filters = {}, [], []

    def send(self, request):
        kind = type(request).__name__
        if kind == "GetUserValues":
            if request.user_id not in self.users:
                raise ResponseException(request, 404, "not found")
            return self.users[request.user_id]
        if kind == "SetUserValues":
            self.users[request.user_id] = request.values
        elif kind == "AddDetailView":
            self.views.append((request.user_id, request.item_id))
        elif kind == "GetItemValues":
            return {"title": "Johnson si Brexit", "category": "news"}
        elif kind.startswith("RecommendItems"):
            self.filters.append(getattr(request, "filter", None))
            return {"recomms": [{"id": "N1", "values": {"title": "Arsenal castiga", "category": "sports"}}]}


fake = FakeRecombee()
site.api = lambda: fake
web = site.app.test_client()

assert web.get("/").headers["Location"].endswith("/login")
assert "Doar litere" in web.post("/login", data={"username": "ana maria"}).text  # spatiu -> respins
assert web.post("/login", data={"username": "ana"}).status_code == 302
assert web.get("/").headers["Location"].endswith("/onboarding")  # utilizator nou -> alege categorii

assert "cel putin o categorie" in web.post("/onboarding", data={}).text
web.post("/onboarding", data={"categories": ["sports", "hack\"} or 1"]})
assert fake.users["ana"] == {"categories": ["sports"]}  # valoarea necunoscuta e ignorata

page = web.get("/")
assert page.status_code == 200 and "Arsenal castiga" in page.text
assert "'category' in {\"sports\"}" in fake.filters[0]  # Top azi foloseste categoriile alese

assert "Johnson si Brexit" in web.get("/stire/N1").text
assert fake.views == [("ana", "N1")]  # click-ul ajunge in Recombee
print("site ok")
