from rest_framework import serializers
from .models import Product, Merchant
from campuses.models import Campus

class CampusSerializer(serializers.ModelSerializer):
    class Meta:
        model = Campus
        fields = ("id", "name", "slug")

class MerchantSerializer(serializers.ModelSerializer):
    class Meta:
        model = Merchant
        fields = ("id", "name", "campus", "featured")

class PublicProductSerializer(serializers.ModelSerializer):
    merchant_name = serializers.CharField(source="merchant.name", read_only=True)
    class Meta:
        model = Product
        fields = ("id", "name", "description", "category", "price_kobo", "merchant", "merchant_name")

class ManageProductSerializer(serializers.ModelSerializer):
    price_kobo = serializers.IntegerField(min_value=1, max_value=1000000000)
    stock = serializers.IntegerField(min_value=0, max_value=1000000)
    version = serializers.IntegerField(read_only=True)
    class Meta:
        model = Product
        fields = ("id", "name", "description", "category", "price_kobo", "stock", "active", "version", "image")
        read_only_fields = ("image",)
