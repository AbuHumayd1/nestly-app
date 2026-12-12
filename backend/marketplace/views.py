from contextlib import nullcontext
from .cache import public_fill_lock
import hashlib
import json
from django.core.cache import caches
from django.db import transaction
from django.http import JsonResponse
from django.views import View
from django.core.paginator import Paginator, InvalidPage
from django.db.models import F, Q
from django.shortcuts import get_object_or_404
from rest_framework import generics, permissions, status
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView
from accounts.permissions import has_campus_role
from campuses.models import Campus
from .models import Merchant, Product, Nomination
from .media import sanitize_image
from .trading import is_accepting
from django.core.files.storage import default_storage
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework import serializers
from .serializers import CampusSerializer, MerchantSerializer, PublicProductSerializer, ManageProductSerializer

class Pages(PageNumberPagination):
    page_size = 24
    max_page_size = 48
    page_size_query_param = "page_size"

def catalogue_categories(request):
    """Resolve an explicit storefront scope, preserving legacy unscoped clients."""
    domain = request.GET.get("domain", "")
    category = request.GET.get("category", "")
    groups = {
        "eats": (Product.Category.EATS,),
        "care": (Product.Category.CARE, Product.Category.ESSENTIALS,
                 Product.Category.ACADEMIC, Product.Category.PACKS),
    }
    if domain and domain not in groups:
        raise ValidationError({"domain": "Unknown storefront"})
    if category and category not in Product.Category.values:
        raise ValidationError({"category": "Unknown category"})
    allowed = groups.get(domain)
    if category and allowed is not None and category not in allowed:
        raise ValidationError({"category": "Category outside storefront"})
    return (category,) if category else allowed

class PublicList(View):
    """Anonymous JSON-only read path; no session/auth or browsable renderer overhead."""
    def get(self, request, *args, **kwargs):
        try:
            size = int(request.GET.get("page_size", "24"))
            page = int(request.GET.get("page", "1"))
            if size < 1 or page < 1:
                raise ValueError
        except ValueError:
            return JsonResponse({"detail": "Invalid pagination"}, status=400)
        # Cache only public, anonymous catalogue projections, never user data or URLs.
        # A short TTL bounds stale availability across workers; checkout always revalidates.
        params_key = [self.__class__.__name__, kwargs.get("slug", ""), min(size, 48), page,
                      request.GET.get("category", ""), request.GET.get("q", "").strip(),
                      request.GET.get("favourites", "") == "1", request.GET.get("merchant", ""),
                      request.GET.get("domain", "")]
        # Do not cache arbitrary long query strings or image URLs with private signatures.
        cacheable = len(params_key[4]) <= 32 and len(params_key[5]) <= 100 and len(params_key[7]) <= 20 and len(params_key[8]) <= 8
        key = hashlib.sha256(json.dumps(params_key).encode()).hexdigest()
        cache = caches["public_catalogue"]
        data = cache.get(key) if cacheable else None
        with public_fill_lock(key) if data is None and cacheable else nullcontext():
            if data is None and cacheable:
                data = cache.get(key)  # A preceding reader may have filled it.
            if data is None:
                try:
                    results = Paginator(self.rows(request, **kwargs), min(size, 48)).page(page)
                except InvalidPage:
                    return JsonResponse({"detail": "Invalid page"}, status=404)
                except ValidationError as exc:
                    return JsonResponse(exc.detail, status=400)
                data = {"count": results.paginator.count,
                        "next": results.next_page_number() if results.has_next() else None,
                        "previous": results.previous_page_number() if results.has_previous() else None,
                        "results": self.serialize_rows(results.object_list)}
                if cacheable and not any("?" in (row.get("image") or "") for row in data["results"]):
                    cache.set(key, data, timeout=2)
        def link(number):
            params = request.GET.copy()
            params["page"] = number
            return request.build_absolute_uri(request.path + "?" + params.urlencode())
        return JsonResponse({
            "count": data["count"],
            "next": link(data["next"]) if data["next"] is not None else None,
            "previous": link(data["previous"]) if data["previous"] is not None else None,
            "results": data["results"],
        })

    def serialize_rows(self, rows):
        return list(rows)

class PublicCampuses(PublicList):
    def rows(self, request, **kwargs):
        return Campus.objects.filter(active=True).order_by("name", "id").values("id", "name", "slug")

class PublicMerchants(PublicList):
    def rows(self, request, slug):
        qs = Merchant.objects.filter(campus__slug=slug, campus__active=True, approved=True, active=True)
        categories = catalogue_categories(request)
        if categories is not None:
            qs = qs.filter(products__category__in=categories, products__active=True, products__stock__gt=0).distinct()
        return qs.order_by("name", "id").values("id", "name", "campus", "featured")

class PublicCampus(View):
    def get(self, request, slug):
        campus = get_object_or_404(Campus, slug=slug, active=True)
        return JsonResponse({"id": campus.pk, "name": campus.name, "slug": campus.slug})

class PublicMerchant(View):
    def get(self, request, slug, pk):
        try:
            categories = catalogue_categories(request)
        except ValidationError as exc:
            return JsonResponse(exc.detail, status=400)
        qs = Merchant.objects.filter(campus__slug=slug, campus__active=True, approved=True, active=True)
        if categories is not None:
            qs = qs.filter(products__active=True, products__category__in=categories).distinct()
        merchant = get_object_or_404(qs, pk=pk)
        return JsonResponse({"id": merchant.pk, "name": merchant.name, "campus": merchant.campus_id, "featured": merchant.featured,"description":merchant.description,"kind":merchant.kind,"preparation_minutes":merchant.preparation_minutes,"open_now":is_accepting(merchant)})

def visible_products(slug):
    return Product.objects.filter(merchant__campus__slug=slug, merchant__campus__active=True,
        merchant__approved=True, merchant__active=True, active=True)

class PublicProduct(View):
    def get(self, request, slug, pk):
        # An active sold-out item has an honest unavailable detail page. Hidden or
        # unapproved products remain inaccessible, including through direct links.
        try:
            categories = catalogue_categories(request)
        except ValidationError as exc:
            return JsonResponse(exc.detail, status=400)
        qs = visible_products(slug).select_related("merchant")
        if categories is not None:
            qs = qs.filter(category__in=categories)
        p = get_object_or_404(qs, pk=pk)
        return JsonResponse({"id": p.pk, "name": p.name, "description": p.description,
            "category": p.category, "price_kobo": p.price_kobo, "merchant": p.merchant_id,
            "merchant_name": p.merchant.name, "featured": p.merchant.featured,
            "image": default_storage.url(p.image.name) if p.image else None, "available": p.stock > 0 and is_accepting(p.merchant)})

class PublicProducts(PublicList):
    def serialize_rows(self, rows):
        data = list(rows)
        for row in data:
            row["image"] = default_storage.url(row["image"]) if row["image"] else None
        return data

    def rows(self, request, slug):
        from .trading import trading_condition
        qs = visible_products(slug).filter(stock__gt=0).filter(trading_condition('merchant__','merchant_id'))
        merchant = request.GET.get("merchant")
        if merchant:
            try:
                merchant = int(merchant)
                if not 1 <= merchant <= 9223372036854775807:
                    raise ValueError
            except ValueError:
                raise ValidationError({"merchant": "Invalid merchant"})
            qs = qs.filter(merchant_id=merchant)
        categories = catalogue_categories(request)
        if categories is not None:
            qs = qs.filter(category__in=categories)
        search = request.GET.get("q", "").strip()
        if len(search) > 100:
            raise ValidationError({"q": "Search too long"})
        if search:
            match = Q(name__icontains=search)
            if request.GET.get("domain") == "eats":
                match |= Q(merchant__name__icontains=search)
            qs = qs.filter(match)
        if request.GET.get("favourites") == "1":
            qs = qs.filter(merchant__featured=True)
        return qs.order_by("id").values("id", "name", "description", "category", "price_kobo", "merchant", "image", merchant_name=F("merchant__name"), featured=F("merchant__featured"))

def owned_merchant(request, pk):
    merchant = get_object_or_404(Merchant, pk=pk, owner=request.user, approved=True, active=True, campus__active=True)
    if not has_campus_role(request.user, merchant.campus_id, "merchant"):
        from rest_framework.exceptions import PermissionDenied
        raise PermissionDenied()
    return merchant

class MyMerchants(generics.ListAPIView):
    serializer_class = MerchantSerializer
    pagination_class = Pages
    def get_queryset(self):
        from accounts.models import RoleAssignment
        campuses = RoleAssignment.objects.filter(user=self.request.user, role="merchant").values("campus_id")
        return Merchant.objects.filter(owner=self.request.user, approved=True, active=True, campus__active=True, campus_id__in=campuses).order_by("id")

class ManageProducts(generics.ListCreateAPIView):
    serializer_class = ManageProductSerializer
    pagination_class = Pages
    def get_queryset(self):
        return Product.objects.filter(merchant=owned_merchant(self.request, self.kwargs["pk"])).order_by("id")
    def get_serializer_context(self):
        context=super().get_serializer_context();context['merchant']=owned_merchant(self.request,self.kwargs['pk']);return context
    def perform_create(self, serializer):
        serializer.save(merchant=owned_merchant(self.request, self.kwargs["pk"]))

class UpdateProduct(APIView):
    def patch(self, request, pk, product_id):
        with transaction.atomic():
            merchant = owned_merchant(request, pk)
            product = get_object_or_404(Product.objects.select_for_update(), pk=product_id, merchant=merchant)
            if type(request.data.get("version")) is not int or request.data["version"] != product.version:
                return Response({"detail": "Catalogue changed; refresh before saving."}, status=status.HTTP_409_CONFLICT)
            serializer = ManageProductSerializer(product, data=request.data, partial=True,context={"merchant":merchant})
            serializer.is_valid(raise_exception=True)
            serializer.save(version=product.version+1)
            return Response(serializer.data)

class ProductImage(APIView):
    parser_classes = [MultiPartParser, FormParser]
    def post(self, request, pk, product_id):
        merchant = owned_merchant(request, pk)
        upload = request.FILES.get("image")
        if upload is None:
            raise ValidationError({"image":"Image required"})
        sanitized = sanitize_image(upload)
        with transaction.atomic():
            product = get_object_or_404(Product.objects.select_for_update(), pk=product_id, merchant=merchant)
            if request.data.get("version") != str(product.version):
                return Response({"detail":"Catalogue changed; refresh before saving."}, status=409)
            product.image.save(sanitized.name, sanitized, save=False)
            product.version += 1
            product.save(update_fields=["image","version"])
        return Response(ManageProductSerializer(product).data)

class NominationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Nomination
        fields = ("name","contact")
    def validate_name(self, value):
        return " ".join(value.split()).casefold()

class CampusNomination(APIView):
    def post(self, request, slug):
        campus = get_object_or_404(Campus, slug=slug, active=True)
        if not has_campus_role(request.user, campus.pk, "customer"):
            return Response({"detail":"Campus customer access required."}, status=403)
        serializer = NominationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        obj, created = Nomination.objects.get_or_create(
            campus=campus, student=request.user, name=serializer.validated_data["name"],
            defaults={"contact":serializer.validated_data.get("contact","")})
        return Response({"submitted":True},status=201 if created else 200)
