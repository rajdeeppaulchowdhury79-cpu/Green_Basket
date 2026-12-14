from django.contrib import admin
from django.urls import path, include
from . import views

urlpatterns = [
    path('', views.store_product.as_view(), name='shop'),
    path('shop-detail/', views.shop_detail, name='shop_detail'),
    path('shop-detail/<slug:slug>/', views.shop_detail, name='shop_detail_product'),
    path('cart/add/<int:product_id>/', views.add_product_to_cart, name='add_product_to_cart'),
    path('cart', views.show_cart, name='showcart'),
    path('checkout', views.checkout, name='checkout'),
    path('cart/<int:cart_item_id>/remove', views.remove_cart_item, name='remove_cart_item'),
    path('cart/<int:product_id>', views.decrease_cart_item , name='decrease_cart_item'),
    path('cart/<int:product_id>/increase', views.increase_cart_item, name='increase_cart_item'),
    path('wishlist', views.wish_list, name='wish_list'),
    path('wishlist-page/', views.wishlist_page, name='wishlist_page'),
    path('wishlist-page/<int:wishlist_item_id>/remove/', views.remove_wishlist_item, name='remove_wishlist_item'),
    path('testimonials/', views.testimonials, name='testimonials'),
    path('about/', views.about, name='about'),
    path('terms-and-conditions/', views.terms_and_conditions, name='terms_and_conditions'),
    path('contact/', views.contact, name='contact'),
    path('profile/', views.profile, name='profile'),
    path('verify-payment/', views.verify_payment, name='verify_payment'),
    path('payment-success/', views.payment_success, name='payment_success'),
    path('orders', views.order, name='orders'), 
    path('chatbot-reply/', views.chatbot_reply, name='chatbot_reply'),

]
