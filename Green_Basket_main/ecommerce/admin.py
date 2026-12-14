from django.conf import settings
from django.contrib import admin

from .models import (
    CartItem,
    Customer,
    OrderPlaced,
    Payment,
    ProductReview,
    Products,
    Testimonial,
    WishlistItem,
)


admin.site.site_header = settings.ADMIN_SITE_HEADER
admin.site.site_title = settings.ADMIN_SITE_TITLE
admin.site.index_title = settings.ADMIN_INDEX_TITLE


@admin.register(Products)
class ProductsAdmin(admin.ModelAdmin):
    list_display = (
        'name',
        'category',
        'price',
        'price_per_kg',
        'stock_quantity',
        'is_available',
    )


@admin.register(ProductReview)
class ProductReviewAdmin(admin.ModelAdmin):
    list_display = ('product', 'user', 'rating', 'created_at')
    list_filter = ('rating',)
    search_fields = ('product__name', 'user__username', 'comment')


@admin.register(Testimonial)
class TestimonialAdmin(admin.ModelAdmin):
    list_display = ('name', 'profession', 'rating')
    list_filter = ('rating',)
    search_fields = ('name', 'profession', 'comment')


@admin.register(WishlistItem)
class WishlistItemAdmin(admin.ModelAdmin):
    list_display = ('id', 'product', 'user')


@admin.register(Customer)
class CustomerModelAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'first_name', 'last_name', 'town_city', 'state', 'pincode', 'mobile', 'email')


@admin.register(CartItem)
class CartItemAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'product', 'quantity')


@admin.register(Payment)
class PaymentModelAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'user',
        'amount',
        'payment_method',
        'razorpay_order_id',
        'razorpay_payment_status',
        'razorpay_payment_id',
        'paid',
    )


@admin.register(OrderPlaced)
class OrderPlacedModelAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'product', 'quantity', 'ordered_date', 'status', 'payment')
