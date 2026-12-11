import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from campuses.models import Campus
from accounts.models import RoleAssignment
from marketplace.models import Merchant, Product

@pytest.fixture
def market(db):
    user = get_user_model().objects.create_user(username="seller")
    campus = Campus.objects.create(name="Campus A", slug="a", active=True)
    RoleAssignment.objects.create(user=user, campus=campus, role="merchant")
    merchant = Merchant.objects.create(campus=campus, owner=user, name="Food", approved=True, active=True)
    product = Product.objects.create(merchant=merchant, name="Rice", category="eats", price_kobo=125000, stock=5, active=True)
    return user, campus, merchant, product

def test_public_visibility(market):
    user, campus, merchant, product = market
    c = APIClient()
    url = "/api/v1/campuses/a/products/"
    assert c.get(url).json()["count"] == 1
    assert c.get(url+"?category=care").json()["count"] == 0
    assert c.get("/api/v1/campuses/b/products/").json()["count"] == 0
    merchant.approved = False
    merchant.save()
    assert c.get(url).json()["count"] == 0

def test_manage_and_stale_version(market):
    user, campus, merchant, product = market
    c = APIClient()
    url = f"/api/v1/merchant/{merchant.pk}/products/{product.pk}/"
    assert c.patch(url, {"version":1,"stock":4}, format="json").status_code == 403
    c.force_authenticate(user)
    assert c.patch(url, {"version":1,"stock":4}, format="json").status_code == 200
    assert c.patch(url, {"version":1,"stock":1}, format="json").status_code == 409
    assert c.patch(url, {"version":2,"price_kobo":0}, format="json").status_code == 400
    product.refresh_from_db()
    assert product.stock == 4
    c.force_authenticate(get_user_model().objects.create_user(username="other"))
    assert c.patch(url, {"version":2,"stock":1}, format="json").status_code == 404

def test_public_contract_and_queries(market, django_assert_num_queries):
    user, campus, merchant, product = market
    Product.objects.bulk_create([Product(merchant=merchant, name=f"Item {i}", category="eats", price_kobo=100000, stock=1, active=True) for i in range(30)])
    c = APIClient()
    url = "/api/v1/campuses/a/products/"
    with django_assert_num_queries(2):
        response = c.get(url)
    assert response.status_code == 200
    data = response.json()
    assert data["count"] == 31
    assert len(data["results"]) == 24
    assert data["results"][0]["merchant_name"] == "Food"
    assert data["results"][0]["merchant"] == merchant.pk
    assert data["results"][0]["price_kobo"] == 125000
    assert data["next"] and data["previous"] is None
    assert c.get(url+"?page=2").json()["count"] == 31
    assert c.get(url+"?category=invalid").status_code == 400
    assert c.get(url+"?page=0").status_code == 400

def test_image_and_nomination(market, settings, tmp_path):
    from io import BytesIO
    from PIL import Image
    from django.core.files.uploadedfile import SimpleUploadedFile
    from marketplace.models import Nomination
    settings.MEDIA_ROOT = tmp_path
    user, campus, merchant, product = market
    client=APIClient()
    client.force_authenticate(user)
    url=f"/api/v1/merchant/{merchant.pk}/products/{product.pk}/image/"
    assert client.post(url, {"version":"1","image":SimpleUploadedFile("bad.jpg",b"invalid")},format="multipart").status_code==400
    buffer=BytesIO()
    Image.new("RGB",(40,40),"red").save(buffer,format="PNG")
    assert client.post(url,{"version":"1","image":SimpleUploadedFile("good.png",buffer.getvalue(),content_type="image/png")},format="multipart").status_code==200
    product.refresh_from_db()
    assert product.version==2 and product.image.name.endswith(".jpg")
    assert client.get("/api/v1/campuses/a/products/").json()["results"][0]["image"]
    nomination="/api/v1/campuses/a/nominations/"
    assert client.post(nomination,{"name":"Local Food"},format="json").status_code==403
    RoleAssignment.objects.create(user=user,campus=campus,role="customer")
    assert client.post(nomination,{"name":"Local Food"},format="json").status_code==201
    assert client.post(nomination,{"name":" local  food "},format="json").status_code==200
    assert Nomination.objects.count()==1
    assert client.get("/api/v1/campuses/a/products/?favourites=1").json()["count"]==0
    merchant.featured=True
    merchant.save()
    assert client.get("/api/v1/campuses/a/products/?favourites=1").json()["count"]==1

def test_public_cache_isolated_and_invalidated(market, django_assert_num_queries):
    from orders.services import checkout, cancel
    import uuid
    user,campus,merchant,product=market
    RoleAssignment.objects.create(user=user,campus=campus,role="customer")
    c=APIClient()
    url="/api/v1/campuses/a/products/"
    with django_assert_num_queries(2):
        assert c.get(url).json()["count"]==1
    with django_assert_num_queries(0):
        assert c.get(url).json()["count"]==1
    assert c.get(url+"?q=unknown").json()["count"]==0
    assert c.get("/api/v1/campuses/b/products/").json()["count"]==0
    order,_=checkout(user,campus,[{"product":product.pk,"quantity":5}],uuid.uuid4())
    assert c.get(url).json()["count"]==0
    cancel(order.pk,user)
    assert c.get(url).json()["count"]==1
    campus.active=False
    campus.save(update_fields=["active"])
    assert c.get(url).json()["count"]==0

def test_public_details_visibility_and_sold_out(market):
    user, campus, merchant, product = market
    client = APIClient()
    base = '/api/v1/campuses/a/'
    assert client.get(base).json()['slug'] == 'a'
    assert client.get(base + f'merchants/{merchant.pk}/').json()['name'] == merchant.name
    detail = base + f'products/{product.pk}/'
    assert client.get(detail).json()['available'] is True
    assert client.get('/api/v1/campuses/other/' + f'products/{product.pk}/').status_code == 404
    product.stock = 0
    product.save()
    assert client.get(detail).json()['available'] is False
    product.active = False
    product.save()
    assert client.get(detail).status_code == 404
    product.active = True
    product.save()
    merchant.approved = False
    merchant.save()
    assert client.get(detail).status_code == 404
    assert client.get(base + f'merchants/{merchant.pk}/').status_code == 404
    campus.active = False
    campus.save()
    assert client.get(base).status_code == 404

def test_merchant_filter_cache_scope_and_category(market):
    user, campus, merchant, product = market
    other = Merchant.objects.create(campus=campus, owner=user, name='Care seller', approved=True, active=True)
    care = Product.objects.create(merchant=other, name='Soap', category='care', price_kobo=10000, stock=2, active=True)
    client = APIClient()
    products = '/api/v1/campuses/a/products/'
    first = client.get(products + f'?merchant={merchant.pk}').json()
    second = client.get(products + f'?merchant={other.pk}').json()
    assert [p['id'] for p in first['results']] == [product.pk]
    assert [p['id'] for p in second['results']] == [care.pk]
    assert client.get(products + '?merchant=invalid').status_code == 400
    assert client.get(products + '?merchant=-1').status_code == 400
    assert client.get(products + '?merchant=999999999999999999999999').status_code == 400
    assert client.get(products + f'?merchant={other.pk}&category=eats').json()['count'] == 0
    sellers = client.get('/api/v1/campuses/a/merchants/?category=eats').json()['results']
    assert [m['id'] for m in sellers] == [merchant.pk]
    assert client.get('/api/v1/campuses/a/merchants/?category=unknown').status_code == 400


def test_storefront_domain_isolation(market):
    user, campus, merchant, food = market
    care_seller = Merchant.objects.create(campus=campus, owner=user, name="Daily Essentials", approved=True, active=True)
    soap = Product.objects.create(merchant=care_seller, name="Soap", category="care", price_kobo=10000, stock=2, active=True)
    notebook = Product.objects.create(merchant=merchant, name="Notebook", category="academic", price_kobo=20000, stock=3, active=True)
    client = APIClient()
    base = "/api/v1/campuses/a/"
    for _ in range(2):
        assert {p["id"] for p in client.get(base+"products/?domain=eats").json()["results"]} == {food.pk}
        assert {p["id"] for p in client.get(base+"products/?domain=care").json()["results"]} == {soap.pk, notebook.pk}
        assert {m["id"] for m in client.get(base+"merchants/?domain=eats").json()["results"]} == {merchant.pk}
        assert {m["id"] for m in client.get(base+"merchants/?domain=care").json()["results"]} == {merchant.pk, care_seller.pk}
    assert client.get(base+"products/?domain=eats&category=care").status_code == 400
    assert client.get(base+"merchants/?domain=care&category=eats").status_code == 400
    assert client.get(base+"products/?domain=invalid").status_code == 400
    assert client.get(base+"products/?domain=eats&q=Soap").json()["count"] == 0
    assert client.get(base+f"products/{soap.pk}/?domain=eats").status_code == 404
    assert client.get(base+f"products/{food.pk}/?domain=care").status_code == 404
    assert client.get(base+f"products/{food.pk}/?domain=eats").status_code == 200
    assert client.get(base+f"products/{soap.pk}/?domain=care").status_code == 200
    assert client.get(base+f"merchants/{care_seller.pk}/?domain=eats").status_code == 404
    assert client.get(base+f"merchants/{care_seller.pk}/?domain=care").status_code == 200
    assert client.get(base+f"merchants/{care_seller.pk}/").status_code == 200
    assert client.get(base+f"merchants/{care_seller.pk}/?domain=invalid").status_code == 400

    assert client.get(base+f"products/{soap.pk}/").status_code == 200

def test_eats_search_matches_kitchen_only_within_domain_and_campus(market):
    user, campus, kitchen, rice = market
    kitchen.name = "Marina Kitchen"
    kitchen.save()
    rinse = Product.objects.create(merchant=kitchen, name="Marina Rinse", category="care",
                                   price_kobo=50000, stock=2, active=True)
    other = Campus.objects.create(name="Campus B", slug="b", active=True)
    elsewhere = Merchant.objects.create(owner=user, campus=other, name=kitchen.name, approved=True, active=True)
    Product.objects.create(merchant=elsewhere, name="Beans", category="eats", price_kobo=70000, stock=2, active=True)
    c = APIClient()
    url = "/api/v1/campuses/a/products/"
    assert [p["id"] for p in c.get(url, {"domain": "eats", "q": "marina"}).json()["results"]] == [rice.pk]
    assert [p["id"] for p in c.get(url, {"domain": "care", "q": "marina"}).json()["results"]] == [rinse.pk]
    assert [p["id"] for p in c.get(url, {"domain": "eats", "q": "rice"}).json()["results"]] == [rice.pk]
