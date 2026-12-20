from django.contrib import admin
from django.urls import path, include
from .views import (
    Home,
    Registration,
    password_reset_confirm,
    password_reset_request,
    password_reset_verify,
)

urlpatterns = [
    path('', Home.as_view(), name='home'),
    path('sign-up', Registration.as_view(), name='sign_up'),
    path('password-reset/', password_reset_request, name='password_reset_request'),
    path('password-reset/verify/', password_reset_verify, name='password_reset_verify'),
    path('password-reset/confirm/', password_reset_confirm, name='password_reset_confirm'),
]
