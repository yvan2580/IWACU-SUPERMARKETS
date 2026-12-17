from django.contrib import admin
from .models import Branch, Order, OrderItem, Product, ProductRequest, Supermarket, TenantMembership


@admin.register(Supermarket)
class SupermarketAdmin(admin.ModelAdmin):
    list_display = ('business_name', 'category', 'status', 'contact_phone', 'listing_management')
    list_filter = ('status', 'category', 'listing_management')
    search_fields = ('business_name', 'slug', 'contact_email', 'contact_phone')
    prepopulated_fields = {'slug': ('business_name',)}


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ('name', 'supermarket', 'category', 'price', 'stock_quantity', 'is_published')
    list_filter = ('is_published', 'category', 'supermarket')
    search_fields = ('name', 'supermarket__business_name', 'category')
    prepopulated_fields = {'slug': ('name',)}


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('reference', 'customer_name', 'status', 'payment_status', 'total', 'created_at')
    list_filter = ('status', 'payment_status', 'payment_method', 'created_at')
    search_fields = ('reference', 'customer_name', 'customer_email', 'customer_phone')
    readonly_fields = ('reference', 'total', 'created_at', 'updated_at')


@admin.register(ProductRequest)
class ProductRequestAdmin(admin.ModelAdmin):
    list_display = ('reference', 'product_name', 'category', 'fulfillment', 'status', 'created_at')
    list_filter = ('fulfillment', 'status', 'created_at')
    search_fields = ('reference', 'product_name', 'category', 'fulfillment_note')
    readonly_fields = ('reference', 'created_at', 'updated_at')


admin.site.register([Branch, TenantMembership, OrderItem])
