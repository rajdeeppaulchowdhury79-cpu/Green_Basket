import secrets
import time
from urllib.parse import urljoin

from django.conf import settings
from django.contrib.auth import get_user_model, login, logout
from django.core.mail import send_mail
from django.shortcuts import render, redirect
from django.views import View
from django.http import HttpResponse
from django.db.models import Count
from django.template.loader import render_to_string
from django.templatetags.static import static
from django.utils.crypto import salted_hmac
from .forms import (
    PasswordResetConfirmForm,
    PasswordResetOTPForm,
    PasswordResetRequestForm,
    RegistrationForm,
)
from django.contrib.auth.mixins import LoginRequiredMixin
from ecommerce.models import CartItem, Customer, Products, WishlistItem


PASSWORD_RESET_USER_SESSION_KEY = "password_reset_user_id"
PASSWORD_RESET_OTP_SESSION_KEY = "password_reset_otp_hash"
PASSWORD_RESET_SENT_SESSION_KEY = "password_reset_otp_sent_at"
PASSWORD_RESET_ATTEMPTS_SESSION_KEY = "password_reset_otp_attempts"
PASSWORD_RESET_VERIFIED_SESSION_KEY = "password_reset_verified_at"
PASSWORD_RESET_OTP_TTL = 10 * 60
PASSWORD_RESET_MAX_ATTEMPTS = 5


def _password_reset_otp_hash(user_id, otp):
    return salted_hmac(
        "accounts.password_reset_otp",
        f"{user_id}:{otp}",
        secret=settings.SECRET_KEY,
    ).hexdigest()


def _clear_password_reset_session(request):
    for key in (
        PASSWORD_RESET_USER_SESSION_KEY,
        PASSWORD_RESET_OTP_SESSION_KEY,
        PASSWORD_RESET_SENT_SESSION_KEY,
        PASSWORD_RESET_ATTEMPTS_SESSION_KEY,
        PASSWORD_RESET_VERIFIED_SESSION_KEY,
    ):
        request.session.pop(key, None)


def password_reset_request(request):
    if request.method == "POST":
        form = PasswordResetRequestForm(request.POST)
        if form.is_valid():
            _clear_password_reset_session(request)
            user = get_user_model().objects.filter(
                email__iexact=form.cleaned_data["email"],
                is_active=True,
            ).first()
            if user:
                otp = f"{secrets.randbelow(1_000_000):06d}"
                recipient_name = user.get_full_name().strip() or user.get_username()
                message = (
                    f"Hi {recipient_name},\n\n"
                    f"Your GreenBasket OTP is {otp}. It expires in 10 minutes.\n\n"
                    "If you did not request this password reset, you can ignore this email."
                )
                html_message = render_to_string(
                    "accounts/password_reset_otp_email.html",
                    {
                        "recipient_name": recipient_name,
                        "otp": otp,
                        "background_image": urljoin(
                            request.build_absolute_uri("/"),
                            static("img/hero-img.jpg"),
                        ),
                    },
                )
                send_mail(
                    "Your GreenBasket password reset code",
                    message,
                    settings.DEFAULT_FROM_EMAIL,
                    [user.email],
                    html_message=html_message,
                    fail_silently=False,
                )
                request.session[PASSWORD_RESET_USER_SESSION_KEY] = user.pk
                request.session[PASSWORD_RESET_OTP_SESSION_KEY] = _password_reset_otp_hash(
                    user.pk, otp
                )
                request.session[PASSWORD_RESET_SENT_SESSION_KEY] = int(time.time())
                request.session[PASSWORD_RESET_ATTEMPTS_SESSION_KEY] = 0
            return redirect("password_reset_verify")
    else:
        form = PasswordResetRequestForm()
    return render(request, "registration/password_reset_request.html", {"form": form})


def password_reset_verify(request):
    form = PasswordResetOTPForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        user_id = request.session.get(PASSWORD_RESET_USER_SESSION_KEY)
        stored_hash = request.session.get(PASSWORD_RESET_OTP_SESSION_KEY)
        sent_at = request.session.get(PASSWORD_RESET_SENT_SESSION_KEY)
        attempts = request.session.get(PASSWORD_RESET_ATTEMPTS_SESSION_KEY, 0)
        if (
            user_id is None
            or stored_hash is None
            or sent_at is None
            or time.time() - sent_at > PASSWORD_RESET_OTP_TTL
        ):
            _clear_password_reset_session(request)
            form.add_error(None, "This code has expired. Please request a new one.")
        elif attempts >= PASSWORD_RESET_MAX_ATTEMPTS:
            _clear_password_reset_session(request)
            form.add_error(None, "Too many incorrect attempts. Please request a new code.")
        else:
            request.session[PASSWORD_RESET_ATTEMPTS_SESSION_KEY] = attempts + 1
            submitted_hash = _password_reset_otp_hash(user_id, form.cleaned_data["otp"])
            if secrets.compare_digest(stored_hash, submitted_hash):
                request.session.pop(PASSWORD_RESET_OTP_SESSION_KEY, None)
                request.session.pop(PASSWORD_RESET_SENT_SESSION_KEY, None)
                request.session.pop(PASSWORD_RESET_ATTEMPTS_SESSION_KEY, None)
                request.session[PASSWORD_RESET_VERIFIED_SESSION_KEY] = int(time.time())
                return redirect("password_reset_confirm")
            form.add_error("otp", "That code is incorrect. Please try again.")
            if attempts + 1 >= PASSWORD_RESET_MAX_ATTEMPTS:
                _clear_password_reset_session(request)
                form.add_error(None, "Too many incorrect attempts. Please request a new code.")
    return render(request, "registration/password_reset_verify.html", {"form": form})


def password_reset_confirm(request):
    user_id = request.session.get(PASSWORD_RESET_USER_SESSION_KEY)
    verified_at = request.session.get(PASSWORD_RESET_VERIFIED_SESSION_KEY)
    if (
        user_id is None
        or verified_at is None
        or time.time() - verified_at > PASSWORD_RESET_OTP_TTL
    ):
        _clear_password_reset_session(request)
        return redirect("password_reset_request")

    user = get_user_model().objects.filter(pk=user_id, is_active=True).first()
    if user is None:
        _clear_password_reset_session(request)
        return redirect("password_reset_request")

    form = PasswordResetConfirmForm(
        user,
        request.POST if request.method == "POST" else None,
    )
    if request.method == "POST" and form.is_valid():
        user.set_password(form.cleaned_data["new_password1"])
        user.save(update_fields=["password"])
        login(request, user)
        _clear_password_reset_session(request)
        return redirect("home")
    return render(request, "accounts/password_reset_confirm.html", {"form": form})


class Home(View):
    def get(self, request):
        count_cart = 0
        cart_product_ids = []
        wishlist_product_ids = []
        if request.user.is_authenticated:
            cart_items = CartItem.objects.filter(user=request.user)
            count_cart = cart_items.count()
            cart_product_ids = list(
                cart_items.values_list('product_id', flat=True)
            )
            wishlist_product_ids = list(
                WishlistItem.objects.filter(user=request.user).values_list(
                    'product_id', flat=True
                )
            )

        product_counts = dict(
            Products.objects.filter(
                is_available=True,
                stock_quantity__gt=0,
            ).values('category')
            .annotate(product_count=Count('pk'))
            .values_list('category', 'product_count')
        )
        ordered_products = Products.objects.filter(
            is_available=True,
            stock_quantity__gt=0,
        ).order_by('-rating', 'name')
        vegetable_products = list(
            ordered_products.filter(
                category=Products.Category.VEGETABLES
            )
        )
        featured_products = list(
            Products.objects.filter(
                is_available=True,
                stock_quantity__gt=0,
                is_featured=True,
            )
            .order_by('-rating', 'name')[:6]
        )
        active_category = request.GET.get('category', '')
        valid_categories = {
            Products.Category.VEGETABLES,
            Products.Category.FRUITS,
        }
        if active_category not in valid_categories:
            active_category = ''

        product_tabs = [
            {
                'label': 'All Products',
                'category': '',
                'active': active_category == '',
            },
            {
                'label': 'Vegetables',
                'category': Products.Category.VEGETABLES,
                'active': active_category == Products.Category.VEGETABLES,
            },
            {
                'label': 'Fruits',
                'category': Products.Category.FRUITS,
                'active': active_category == Products.Category.FRUITS,
            },
        ]
        selected_products = ordered_products
        if active_category:
            selected_products = selected_products.filter(
                category=active_category
            )
        home_products = list(selected_products[:8])
        selected_product_count = (
            product_counts.get(active_category, 0)
            if active_category
            else sum(product_counts.values())
        )

        return render(
            request,
            'ecommerce/index.html',
            {
                'count_cart': count_cart,
                'cart_product_ids': cart_product_ids,
                'wishlist_product_ids': wishlist_product_ids,
                'product_tabs': product_tabs,
                'active_category': active_category,
                'home_products': home_products,
                'vegetable_products': vegetable_products,
                'featured_products': featured_products,
                'rating_range': range(1, 6),
                'has_more_products': selected_product_count > len(home_products),
            },
        )


class Registration(View):
    def get(self, request):
        form = RegistrationForm()
        return render(request, 'registration/sign_up.html', {'form': form})

    def post(self, request):
        form = RegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            customer = Customer.objects.create(user=user, first_name=user.first_name, last_name=user.last_name, email=user.email)
            customer.save()
            
            login(request=request, user=user)
            return redirect('home')
        return render(request, 'registration/sign_up.html', {'form': form})
