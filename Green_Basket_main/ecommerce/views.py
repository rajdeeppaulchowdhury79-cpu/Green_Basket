import json
import re
import urllib.error
import urllib.request
import uuid
from decimal import Decimal
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import razorpay
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import redirect_to_login
from django.core.mail import EmailMessage
from django.core.paginator import Paginator
from django.db import models, transaction
from django.db.models import Avg, Case, Count, F, Value, When
from django.http import Http404, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .forms import ContactForm, CustomerForm, CustomerProfileForm, ProductReviewForm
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

FREE_SHIPPING_THRESHOLD = Decimal("300.00")
STANDARD_SHIPPING_COST = Decimal("30.00")
MAX_USER_CART_ITEM_QUANTITY = 5


def _get_cart_count(user):
    if not user.is_authenticated:
        return 0
    return CartItem.objects.filter(
        user=user,
        quantity__gt=0,
        product__is_available=True,
        product__stock_quantity__gt=0,
    ).count()


def contact(request):
    initial = {}
    if request.user.is_authenticated:
        customer = Customer.objects.filter(user=request.user).order_by('-pk').first()
        if customer:
            initial = {
                'name': '{} {}'.format(customer.first_name, customer.last_name).strip(),
                'email': customer.email,
            }

    form = ContactForm(
        request.POST if request.method == 'POST' else None,
        initial=initial,
    )
    if request.method == 'POST' and form.is_valid():
        EmailMessage(
            subject='New contact form message',
            body=(
                'Name: {name}\n'
                'Email: {email}\n\n'
                'Message:\n{message}'
            ).format(**form.cleaned_data),
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[settings.CONTACT_EMAIL],
            reply_to=[form.cleaned_data['email']],
        ).send()
        request.session['contact_submitted'] = True
        return redirect('contact')

    submitted = request.session.pop('contact_submitted', False)
    return render(
        request,
        'ecommerce/contact.html',
        {
            'form': form,
            'submitted': submitted,
            'count_cart': _get_cart_count(request.user),
        },
    )


def testimonials(request):
    return render(
        request,
        'ecommerce/testimonial.html',
        {
            'count_cart': _get_cart_count(request.user),
            'testimonials': Testimonial.objects.all(),
            'star_range': range(1, 6),
        },
    )


def _render_static_page(request, template_name):
    return render(
        request,
        template_name,
        {'count_cart': _get_cart_count(request.user)},
    )


def about(request):
    return _render_static_page(request, 'ecommerce/about.html')


def terms_and_conditions(request):
    return _render_static_page(request, 'ecommerce/terms_and_conditions.html')


@login_required
def profile(request):
    customer = Customer.objects.filter(user=request.user).order_by('-pk').first()
    initial = {}
    if customer is None:
        initial = {
            'first_name': request.user.first_name,
            'last_name': request.user.last_name,
            'email': request.user.email,
        }

    form = CustomerProfileForm(
        request.POST if request.method == 'POST' else None,
        request.FILES if request.method == 'POST' else None,
        instance=customer,
        initial=initial,
    )
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            customer = form.save(commit=False)
            customer.user = request.user
            customer.save()

            user = request.user
            user.first_name = customer.first_name
            user.last_name = customer.last_name
            user.email = customer.email
            user.save(update_fields=['first_name', 'last_name', 'email'])
        messages.success(request, 'Your profile has been updated.')
        return redirect('profile')

    return render(
        request,
        'ecommerce/profile.html',
        {
            'form': form,
            'customer': customer,
            'count_cart': _get_cart_count(request.user),
        },
    )


def shop_detail(request, slug=None):
    available_products = Products.objects.filter(
        is_available=True,
        stock_quantity__gt=0,
    )
    product = (
        get_object_or_404(available_products, slug=slug)
        if slug
        else available_products.order_by('pk').first()
    )
    if product is None:
        raise Http404
    show_reviews = request.GET.get('tab') == 'reviews'
    if request.method == 'POST' and product:
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())

        existing_review = ProductReview.objects.filter(
            product=product,
            user=request.user,
        ).first()
        review_form = ProductReviewForm(request.POST, instance=existing_review)
        show_reviews = True
        if review_form.is_valid():
            review = review_form.save(commit=False)
            review.product = product
            review.user = request.user
            review.save()
            return redirect(
                '{}?tab=reviews'.format(
                    reverse('shop_detail_product', kwargs={'slug': product.slug})
                )
            )
    else:
        review_form = ProductReviewForm()

    cart_product_ids = []
    product_cart_item = None
    if request.user.is_authenticated:
        cart_product_ids = list(
            CartItem.objects.filter(
                user=request.user,
                quantity__gt=0,
            ).values_list('product_id', flat=True)
        )
        if product:
            product_cart_item = CartItem.objects.filter(
                user=request.user,
                product=product,
            ).first()

    related_products = Products.objects.none()
    if product:
        related_products = Products.objects.filter(
            is_available=True,
            stock_quantity__gt=0,
            category=product.category
        ).exclude(pk=product.pk)

    review_sort = request.GET.get('sort', 'recent')
    reviews = ProductReview.objects.none()
    product_rating = product.rating if product else 0
    if product:
        reviews = product.reviews.select_related('user')
        if review_sort == 'rating':
            reviews = reviews.order_by('-rating', '-created_at', '-pk')
        else:
            review_sort = 'recent'
            reviews = reviews.order_by('-created_at', '-rating', '-pk')

        average_rating = reviews.aggregate(average=Avg('rating'))['average']
        if average_rating is not None:
            product_rating = average_rating

    review_page = Paginator(reviews, 2).get_page(request.GET.get('page'))
    detail_url = (
        reverse('shop_detail_product', kwargs={'slug': product.slug})
        if product
        else reverse('shop_detail')
    )

    return render(
        request,
        'ecommerce/shop-detail.html',
        {
            'product': product,
            'detail_url': detail_url,
            'return_url': request.get_full_path(),
            'product_in_cart': product_cart_item is not None,
            'cart_quantity': (
                product_cart_item.quantity if product_cart_item else 0
            ),
            'cart_product_ids': cart_product_ids,
            'product_rating': product_rating,
            'rating_range': range(1, 6),
            'review_page': review_page,
            'review_form': review_form,
            'review_sort': review_sort,
            'show_reviews': show_reviews,
            'related_products': related_products[:8],
            'featured_products': Products.objects.filter(
                is_available=True,
                stock_quantity__gt=0,
                is_featured=True,
            )[:7],
            'count_cart': _get_cart_count(request.user),
        },
    )


class store_product(View):

    def get(self, request):
        query = request.GET.get('query', '').strip()
        products = Products.objects.filter(
            is_available=True,
            stock_quantity__gt=0,
        )

        category_counts = dict(
            Products.objects.filter(
                is_available=True,
                stock_quantity__gt=0,
            ).values_list('category').annotate(total=Count('id'))
        )
        categories_formatted = {
            category: category_counts.get(category, 0)
            for category, _ in Products.Category.choices
        }

        cart_product_ids = []
        wishlist_product_ids = []
        if request.user.is_authenticated:
            cart_product_ids = CartItem.objects.filter(
                user=request.user
            ).values_list('product_id', flat=True)
            wishlist_product_ids = WishlistItem.objects.filter(
                user=request.user
            ).values_list('product_id', flat=True)

        valid_categories = {
            category for category, _ in Products.Category.choices
        }
        selected_categories = [
            category
            for category in request.GET.getlist('category')
            if category in valid_categories
        ]
        show_featured = request.GET.get('featured') == '1'
        if query:
            products = products.filter(name__icontains=query)
        if selected_categories:
            products = products.filter(category__in=selected_categories)
        if show_featured:
            products = products.filter(is_featured=True)

        selected_price = request.GET.get('rangeInput', '0')
        if not selected_price.isdigit():
            selected_price = '0'
        if int(selected_price) > 0:
            products = products.filter(
                price__lte=int(selected_price)
            )

        sort_options = [
            ('rating', 'Rating (5 star first)', ('-rating', 'name')),
            ('price_high', 'Price high to low', ('-price_per_kg', 'name')),
            ('price_low', 'Price low to high', ('price_per_kg', 'name')),
            ('alphabetical', 'Alphabetically', ('name', 'pk')),
        ]
        sort = request.GET.get('sort', 'alphabetical')
        sort_configuration = {
            value: (label, ordering)
            for value, label, ordering in sort_options
        }
        if sort not in sort_configuration:
            sort = 'alphabetical'
        sort_label, ordering = sort_configuration[sort]
        products = products.order_by(*ordering)

        def sort_url(sort_value):
            params = request.GET.copy()
            params.pop('page', None)
            params['sort'] = sort_value
            return '{}?{}'.format(request.path, params.urlencode())

        sort_links = [
            (value, label, sort_url(value))
            for value, label, _ in sort_options
        ]

        featured_queryset = Products.objects.filter(
            is_available=True,
            stock_quantity__gt=0,
            is_featured=True,
        ).order_by('-created_at', '-pk')
        featured_products = featured_queryset[:3]
        featured_has_more = featured_queryset.count() > 3
        featured_more_url = ''
        if featured_has_more and not show_featured:
            featured_params = request.GET.copy()
            featured_params.pop('page', None)
            featured_params['featured'] = '1'
            featured_more_url = '{}?{}'.format(
                request.path, featured_params.urlencode()
            )

        product_page = Paginator(products, 6).get_page(
            request.GET.get('page')
        )
        context = {
            'catalog_items': product_page,
            'all_categories': categories_formatted,
            'selected_categories': selected_categories,
            'selected_price': selected_price,
            'featured_products': featured_products,
            'featured_has_more': featured_has_more and not show_featured,
            'featured_more_url': featured_more_url,
            'show_featured': show_featured,
            'sort': sort,
            'sort_label': sort_label,
            'sort_options': sort_links,
            'next_page_number': (
                product_page.next_page_number()
                if product_page.has_next()
                else None
            ),
            'has_next_page': product_page.has_next(),
            'has_previous_page': product_page.has_previous(),
            'previous_page_number': (
                product_page.previous_page_number()
                if product_page.has_previous()
                else None
            ),
            'last_page_number': product_page.paginator.num_pages,
            'current_page': product_page.number,
            'query': query,
            'count_cart': _get_cart_count(request.user),
            'cart_product_ids': list(cart_product_ids),
            'wishlist_product_ids': list(wishlist_product_ids),
        }
        return render(request, './ecommerce/shop.html', context)


@login_required
@require_POST
def add_product_to_cart(request, product_id):
    product = get_object_or_404(Products, pk=product_id)

    fallback_url = reverse(
        'shop_detail_product',
        kwargs={'slug': product.slug},
    )
    redirect_target = _sanitize_cart_return_url(
        request,
        request.POST.get('return_url'),
        fallback_url,
    )

    if not product.is_available or product.stock_quantity < 1:
        messages.warning(request, f"{product.name} is currently out of stock.")
        return redirect(redirect_target)

    existing_item = CartItem.objects.filter(product=product, user=request.user).first()
    current_qty = existing_item.quantity if existing_item else 0

    if current_qty + 1 > product.stock_quantity:
        messages.warning(
            request,
            f"Only {product.stock_quantity} left in stock for {product.name}."
        )
        return redirect(redirect_target)

    cart_item, created = CartItem.objects.get_or_create(
        product=product,
        user=request.user,
        defaults={'quantity': 1},
    )

    if not created:
        updated = CartItem.objects.filter(
            pk=cart_item.pk,
            quantity__lt=MAX_USER_CART_ITEM_QUANTITY,
        ).update(quantity=F('quantity') + 1)

        if not updated:
            messages.warning(
                request,
                f'Maximum {MAX_USER_CART_ITEM_QUANTITY} items can be added to the cart for this product.',
            )

    return redirect(redirect_target)


@require_POST
def wish_list(request):
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Please log in to update your wishlist.'}, status=401)

    prod_id = request.POST.get('prod_id')
    if not prod_id:
        return JsonResponse({'error': 'A product ID is required.'}, status=400)

    product = get_object_or_404(Products, id=prod_id)
    wishlist_item = WishlistItem.objects.filter(user=request.user, product=product)

    if wishlist_item.exists():
        wishlist_item.delete()
        status = 'removed'
    else:
        WishlistItem.objects.create(user=request.user, product=product)
        status = 'added'

    return JsonResponse({'status': status})


@login_required
def wishlist_page(request):
    wishlist_items = WishlistItem.objects.filter(
        user=request.user,
        product__is_available=True,
        product__stock_quantity__gt=0,
    ).select_related('product')
    return render(
        request,
        'ecommerce/wishlist.html',
        {
            'wishlist_items': wishlist_items,
            'count_cart': _get_cart_count(request.user),
        },
    )


@login_required
@require_POST
def remove_wishlist_item(request, wishlist_item_id):
    wishlist_item = get_object_or_404(
        WishlistItem,
        id=wishlist_item_id,
        user=request.user,
    )
    wishlist_item.delete()
    return redirect('wishlist_page')


def _get_cart_context(user):
    cart = CartItem.objects.none()
    if user.is_authenticated:
        cart = CartItem.objects.filter(
            user=user,
            quantity__gt=0,
            product__is_available=True,
            product__stock_quantity__gt=0,
        ).select_related('product')
    subtotal = Decimal("0.00")

    for item in cart:
        item.total_price = item.product.price * item.quantity
        subtotal += item.total_price

    free_shipping = subtotal > FREE_SHIPPING_THRESHOLD
    shipping_cost = (
        Decimal("0.00") if free_shipping else STANDARD_SHIPPING_COST
    )
    total_amount = subtotal + shipping_cost
    context = {
        'cart': cart,
        'count_cart': cart.count(),
        'subtotal': subtotal,
        'free_shipping': free_shipping,
        'shipping_cost': shipping_cost,
        'total_amount': total_amount,
    }
    return context


@login_required
def show_cart(request):
    context = _get_cart_context(request.user)
    return render(request, './ecommerce/cart.html', context)


@login_required
def checkout(request):
    customer = Customer.objects.filter(user=request.user).order_by('-pk').first()
    form = CustomerForm(
        request.POST if request.method == 'POST' else None,
        instance=customer,
    )
    cart_context = _get_cart_context(request.user)
    cart_items = list(cart_context['cart'])
    context = {'form': form, **cart_context}

    if request.method == 'POST':
        payment_method = request.POST.get('payment_method')
        if payment_method not in Payment.Method.values:
            form.add_error(None, 'Please choose a valid payment method.')
        if not cart_items:
            form.add_error(None, 'Your cart is empty. Add items before placing an order.')

        for item in cart_items:
            if not item.product.is_available or item.quantity > item.product.stock_quantity:
                form.add_error(
                    None,
                    f"Only {item.product.stock_quantity} left in stock for {item.product.name}."
                )

        if form.is_valid():
            customer = form.save(commit=False)
            customer.user = request.user

            if payment_method == Payment.Method.CASH_ON_DELIVERY:
                try:
                    with transaction.atomic():
                        customer.save()
                        payment = Payment.objects.create(
                            user=request.user,
                            amount=float(cart_context['total_amount']),
                            payment_method=Payment.Method.CASH_ON_DELIVERY,
                            razorpay_order_id=f"COD-{uuid.uuid4().hex[:8].upper()}",
                            razorpay_payment_status='pending',
                        )
                        OrderPlaced.objects.bulk_create([
                            OrderPlaced(
                                user=request.user,
                                product=item.product,
                                quantity=item.quantity,
                                payment=payment,
                            )
                            for item in cart_items
                        ])

                        for item in cart_items:
                            updated = Products.objects.filter(
                                pk=item.product.pk,
                                stock_quantity__gte=item.quantity,
                            ).update(
                                stock_quantity=F('stock_quantity') - item.quantity,
                                is_available=Case(
                                    When(stock_quantity=item.quantity, then=Value(False)),
                                    default=F('is_available'),
                                ),
                            )
                            if not updated:
                                raise ValueError(f"{item.product.name} just went out of stock.")

                        CartItem.objects.filter(
                            pk__in=[item.pk for item in cart_items],
                            user=request.user,
                        ).delete()
                    return redirect('orders')
                except ValueError as exc:
                    form.add_error(None, str(exc))
                    return render(request, './ecommerce/checkout.html', context)

            customer.save()

            client = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))
            amount = int(cart_context['total_amount'] * 100)
            razorpay_order = client.order.create(data={
                'amount': amount,
                'currency': 'INR',
                'receipt': f"rcpt_{request.user.id}_{uuid.uuid4().hex[:8]}",
                'payment_capture': 1,
            })
            Payment.objects.create(
                user=request.user,
                amount=amount / 100,
                payment_method=Payment.Method.ONLINE,
                razorpay_order_id=razorpay_order['id'],
                razorpay_payment_status=razorpay_order['status'],
            )
            context.update({
                'razorpay_order_id': razorpay_order['id'],
                'razorpay_key_id': settings.RAZORPAY_KEY_ID,
                'amount': amount,
            })

    return render(request, './ecommerce/checkout.html', context)


@login_required
def order(request):
    order_placed = (
        OrderPlaced.objects.filter(user=request.user)
        .select_related('product', 'payment')
        .order_by('-ordered_date', '-pk')
    )
    context = {
        'order_placed': order_placed,
        'count_cart': _get_cart_count(request.user),
    }
    return render(request, './ecommerce/orders.html', context)


@csrf_exempt
def verify_payment(request):
    """
    Receives checkout response data and cryptographically verifies the signature.
    """
    if request.method == "POST":
        try:
            data = json.loads(request.body)
            client = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))
            params_dict = {
                'razorpay_order_id': data.get('razorpay_order_id'),
                'razorpay_payment_id': data.get('razorpay_payment_id'),
                'razorpay_signature': data.get('razorpay_signature'),
            }

            client.utility.verify_payment_signature(params_dict)

            order_id = data.get('razorpay_order_id')
            payment_id = data.get('razorpay_payment_id')

            try:
                with transaction.atomic():
                    payment = Payment.objects.select_for_update().get(razorpay_order_id=order_id)
                    if not payment.paid:
                        payment.razorpay_payment_status = 'captured'
                        payment.razorpay_payment_id = payment_id
                        payment.paid = True
                        payment.save()

                        cart_items = list(
                            CartItem.objects.filter(user=payment.user).select_related('product')
                        )
                        OrderPlaced.objects.bulk_create([
                            OrderPlaced(
                                user=payment.user,
                                product=item.product,
                                quantity=item.quantity,
                                payment=payment,
                            )
                            for item in cart_items
                        ])

                        out_of_stock_items = False
                        for item in cart_items:
                            updated = Products.objects.filter(
                                pk=item.product.pk,
                                stock_quantity__gte=item.quantity,
                            ).update(
                                stock_quantity=F('stock_quantity') - item.quantity,
                                is_available=Case(
                                    When(stock_quantity=item.quantity, then=Value(False)),
                                    default=F('is_available'),
                                ),
                            )
                            if not updated:
                                out_of_stock_items = True

                        if out_of_stock_items:
                            payment.razorpay_payment_status = 'captured_out_of_stock'
                            payment.save(update_fields=['razorpay_payment_status'])

                        CartItem.objects.filter(
                            pk__in=[item.pk for item in cart_items],
                            user=payment.user,
                        ).delete()
            except Payment.DoesNotExist:
                pass

            return JsonResponse({"status": "Payment verified successfully!"}, status=200)

        except razorpay.errors.SignatureVerificationError:
            return JsonResponse({"status": "Payment verification failed!"}, status=400)

    return JsonResponse({"error": "Invalid request method"}, status=400)


@login_required
@require_POST
def remove_cart_item(request, cart_item_id):
    cart_item = get_object_or_404(CartItem, id=cart_item_id, user=request.user)
    cart_item.delete()
    return redirect('showcart')


@login_required
@require_POST
def decrease_cart_item(request, product_id):
    item = CartItem.objects.filter(
        user=request.user,
        product_id=product_id,
    ).first()
    if item:
        if item.quantity <= 1:
            item.delete()
        else:
            item.quantity -= 1
            item.save(update_fields=['quantity'])

    return redirect(_get_cart_return_url(request, reverse('showcart')))


@login_required
@require_POST
def increase_cart_item(request, product_id):
    item = CartItem.objects.filter(
        user=request.user,
        product_id=product_id,
    ).select_related('product').first()
    if item:
        max_allowed = min(MAX_USER_CART_ITEM_QUANTITY, item.product.stock_quantity)
        if not item.product.is_available or max_allowed < 1:
            messages.warning(request, f"{item.product.name} is currently out of stock.")
        else:
            updated = CartItem.objects.filter(
                pk=item.pk,
                quantity__lt=max_allowed,
            ).update(quantity=F('quantity') + 1)
            if not updated:
                messages.warning(
                    request,
                    f"Maximum {max_allowed} items can be added to the cart for {item.product.name}.",
                )

    return redirect(_get_cart_return_url(request, reverse('showcart')))


def _sanitize_cart_return_url(request, return_url, fallback_url):
    if not return_url or not url_has_allowed_host_and_scheme(
        return_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return fallback_url

    split_url = urlsplit(return_url)
    query = [
        (key, value)
        for key, value in parse_qsl(split_url.query, keep_blank_values=True)
        if key not in {'csrfmiddlewaretoken', 'return_url'}
    ]
    return urlunsplit((
        split_url.scheme,
        split_url.netloc,
        split_url.path,
        urlencode(query, doseq=True),
        '',
    ))


def _get_cart_return_url(request, fallback_url):
    return_url = request.POST.get('return_url')
    return _sanitize_cart_return_url(request, return_url, fallback_url)


def _build_store_context(query_text):
    words = [w.lower() for w in re.findall(r"[a-zA-Z]+", query_text)]
    matched_qs = Products.objects.none()

    for word in words:
        stem = word[:-2] if word.endswith("es") and len(word) > 3 else word.rstrip("s")
        for term in {word, stem}:
            if term:
                matched_qs = matched_qs | Products.objects.filter(
                    is_available=True,
                    stock_quantity__gt=0,
                ).filter(
                    models.Q(name__icontains=term) | models.Q(category__icontains=term)
                )

    matched = list(matched_qs.distinct())
    all_available = list(
        Products.objects.filter(
            is_available=True,
            stock_quantity__gt=0,
        )
    )

    catalog_source = matched if matched else all_available
    products_line = ", ".join(
        f"{p.name}: Rs.{p.price_per_kg}/{Products.WeightUnit.KILOGRAMS.value}"
        for p in catalog_source
    ) or "Fresh fruits and vegetables"

    all_names_line = ", ".join(
        f"{p.name} (Rs.{p.price_per_kg}/{Products.WeightUnit.KILOGRAMS.value})"
        for p in all_available
    )

    return (
        f"Store: GreenBasket (Sector V, Salt Lake, Kolkata, India). "
        f"Delivery area: India only (NO international shipping). "
        f"Shipping fee: Free above Rs.{FREE_SHIPPING_THRESHOLD}; Rs.{STANDARD_SHIPPING_COST} below Rs.{FREE_SHIPPING_THRESHOLD}. "
        f"Payment: Razorpay (UPI/RuPay/Online) and Cash on Delivery (COD). "
        f"Matched items: {products_line}. "
        f"Full available catalog: {all_names_line}."
    )


def chatbot_reply(request):
    if request.method != "POST":
        return JsonResponse({"error": "POST method required."}, status=405)

    try:
        data = json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return JsonResponse({"error": "Invalid JSON."}, status=400)

    user_msg = (data.get("message") or "").strip()[:250]
    if not user_msg:
        return JsonResponse({"reply": "Ask a quick question about GreenBasket items, shipping, or login."})

    api_key = getattr(settings, "GEMINI_API_KEY", "")
    fallback_reply = (
        f"GreenBasket offers free shipping over Rs.{FREE_SHIPPING_THRESHOLD} "
        f"(Rs.{STANDARD_SHIPPING_COST} below), UPI/Razorpay & COD, and fresh produce in Shop."
    )

    if not api_key:
        return JsonResponse({"reply": fallback_reply})

    context_info = _build_store_context(user_msg)
    system_prompt = (
        "You are GreenBasket's store assistant. Reply in 1-2 short sentences using plain text. "
        "Stay accurate to the store context; if unsure, tell the user to check Shop or Contact. "
        + context_info
    )

    payload = {
        "systemInstruction": {
            "parts": [{"text": system_prompt}]
        },
        "contents": [
            {
                "role": "user",
                "parts": [{"text": user_msg}]
            }
        ],
        "generationConfig": {
            "temperature": 0.3,
            "maxOutputTokens": 220,
        },
    }

    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"gemini-3.5-flash-lite:generateContent?key={api_key}"
    )
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        candidates = body.get("candidates") or []
        parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
        reply_text = "".join(p.get("text", "") for p in parts).strip()
        return JsonResponse({"reply": reply_text or fallback_reply})
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            return JsonResponse({"reply": "Rate limit reached for a moment. " + fallback_reply})
        return JsonResponse({"reply": fallback_reply})
    except Exception:
        return JsonResponse({"reply": fallback_reply})
