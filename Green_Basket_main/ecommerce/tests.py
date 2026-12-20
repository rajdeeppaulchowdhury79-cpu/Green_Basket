from decimal import Decimal
from datetime import timedelta
from io import BytesIO, StringIO
import re
from unittest.mock import patch
from contextlib import redirect_stdout
from tempfile import TemporaryDirectory

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.contrib.auth.models import User
from django.urls import reverse
from django.utils import timezone
from PIL import Image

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


class ContactPageTests(TestCase):
    def test_contact_page_uses_shared_navigation_and_kolkata_sector_v_map(self):
        response = self.client.get(reverse('contact'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'href="{}"'.format(reverse('contact')))
        self.assertContains(
            response,
            'href="{}" class="text-white">Sector V, Salt Lake, Kolkata'.format(
                reverse('contact')
            ),
        )
        self.assertContains(
            response,
            'href="{}" class="text-white">Email@Example.com'.format(
                reverse('contact')
            ),
        )
        self.assertContains(response, 'Sector%20V%2C%20Salt%20Lake%2C%20Kolkata')
        self.assertContains(response, 'Sector V, Salt Lake, Kolkata, West Bengal, India')
        self.assertNotContains(response, 'New York')

    def test_contact_form_uses_django_fields_and_prefills_checkout_customer(self):
        user = User.objects.create_user(username='contact-customer', password='password')
        Customer.objects.create(
            user=user,
            first_name='Taylor',
            last_name='Customer',
            address='42 Market Street',
            town_city='Bengaluru',
            state='KA',
            pincode='560001',
            mobile='9876543210',
            email='taylor@example.com',
        )
        product = Products.objects.create(
            name='Apple',
            slug='contact-apple',
            description='Fresh apple',
            image='products/images/apple.jpg',
            price_per_kg='2.50',
            stock_quantity=10,
        )
        CartItem.objects.create(user=user, product=product, quantity=2)
        second_product = Products.objects.create(
            name='Orange',
            slug='contact-orange',
            description='Fresh orange',
            image='products/images/orange.jpg',
            price_per_kg='3.00',
            stock_quantity=10,
        )
        CartItem.objects.create(user=user, product=second_product, quantity=3)
        self.client.force_login(user)

        response = self.client.get(reverse('contact'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            'class="container-fluid bg-dark text-white-50 footer pt-5"',
        )
        self.assertContains(response, 'name="name"')
        self.assertContains(response, 'name="email"')
        self.assertContains(response, 'name="message"')
        self.assertContains(response, 'value="Taylor Customer"')
        self.assertContains(response, 'value="taylor@example.com"')
        self.assertEqual(response.context['count_cart'], 2)
        self.assertContains(
            response,
            'style="top: -5px; left: 15px; height: 20px; min-width: 20px;">2</span>',
        )
        self.assertEqual(response.context['form']['name'].value(), 'Taylor Customer')
        self.assertEqual(response.context['form']['email'].value(), 'taylor@example.com')

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.console.EmailBackend')
    def test_valid_contact_submission_prints_email_and_shows_submitted_button(self):
        output = StringIO()
        with redirect_stdout(output):
            response = self.client.post(
                reverse('contact'),
                {
                    'name': 'Taylor Customer',
                    'email': 'taylor@example.com',
                    'message': 'Please contact me.',
                },
            )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], reverse('contact'))
        self.assertIn('Subject: New contact form message', output.getvalue())
        self.assertIn('To: info@example.com', output.getvalue())
        self.assertIn('Please contact me.', output.getvalue())

        response = self.client.get(reverse('contact'))

        self.assertContains(response, '>Submitted</button>')
        self.assertContains(response, 'disabled')

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.console.EmailBackend')
    def test_invalid_contact_submission_does_not_send_email(self):
        output = StringIO()
        with redirect_stdout(output):
            response = self.client.post(
                reverse('contact'),
                {'name': 'Taylor Customer', 'email': 'not-an-email', 'message': ''},
            )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['form'].errors)
        self.assertEqual(output.getvalue(), '')


class SharedFooterTests(TestCase):
    def test_anonymous_user_can_follow_navbar_home_link(self):
        response = self.client.get(reverse('shop'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            'href="{}" class="navbar-brand"'.format(reverse('home')),
        )
        self.assertEqual(self.client.get(reverse('home')).status_code, 200)

    def test_homepage_bestsellers_use_featured_products_and_add_to_cart(self):
        featured = [
            Products.objects.create(
                name='Homepage Featured {}'.format(index),
                slug='homepage-featured-{}'.format(index),
                description='Featured product',
                image='products/images/homepage-featured-{}.jpg'.format(index),
                price_per_kg='2.50',
                stock_quantity=10,
                rating=4,
                is_featured=True,
            )
            for index in range(7)
        ]
        user = User.objects.create_user(
            username='homepage-featured-customer',
            password='password',
        )
        self.client.force_login(user)

        response = self.client.get(reverse('home'))

        self.assertEqual(response.status_code, 200)
        homepage_featured = list(response.context['featured_products'])
        self.assertEqual(len(homepage_featured), 6)
        self.assertTrue(all(product.is_featured for product in homepage_featured))
        self.assertContains(response, 'Shop our most popular produce, carefully selected for unbeatable taste and premium quality.')
        self.assertContains(response, homepage_featured[0].name)
        self.assertContains(response, homepage_featured[0].image.url)
        self.assertContains(response, 'aria-label="4 out of 5 stars"')
        self.assertNotContains(response, 'best-product-1.jpg')

        add_url = reverse('add_product_to_cart', args=[homepage_featured[0].id])
        self.assertContains(response, 'action="{}"'.format(add_url))
        add_response = self.client.post(
            add_url,
            {'quantity': '1', 'return_url': reverse('home')},
        )
        self.assertRedirects(add_response, reverse('home'))
        self.assertTrue(
            CartItem.objects.filter(
                user=user,
                product=homepage_featured[0],
                quantity=1,
            ).exists()
        )
        refreshed_home = self.client.get(reverse('home'))
        self.assertIn(
            homepage_featured[0].id,
            refreshed_home.context['cart_product_ids'],
        )
        self.assertContains(refreshed_home, 'Go to cart')

    def test_exotic_fruit_banner_copy_and_buy_link(self):
        response = self.client.get(reverse('home'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            'Handpicked directly from trusted orchards, our fresh exotic fruits bring you pure natural sweetness, essential nutrients, and farm-to-table freshness in every bite.',
        )
        self.assertContains(
            response,
            'href="{}?category=fruits" class="banner-btn'.format(
                reverse('shop')
            ),
        )

    def test_homepage_vegetable_carousel_uses_database_product_cards(self):
        vegetable = Products.objects.create(
            name='Carousel Carrot',
            slug='carousel-carrot',
            category=Products.Category.VEGETABLES,
            description='Fresh carrot',
            image='products/images/carousel-carrot.jpg',
            price_per_kg='1.50',
            stock_quantity=10,
        )
        Products.objects.create(
            name='Carousel Apple',
            slug='carousel-apple',
            category=Products.Category.FRUITS,
            description='Fresh apple',
            image='products/images/carousel-apple.jpg',
            price_per_kg='2.50',
            stock_quantity=10,
        )

        response = self.client.get(reverse('home'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['vegetable_products'], [vegetable])
        self.assertContains(response, 'class="owl-carousel owl-theme vegetable-carousel"')
        self.assertContains(response, '>Carousel Carrot</h4>')
        self.assertContains(response, 'product-card-body')

    def test_homepage_promo_cards_link_to_their_shop_categories(self):
        response = self.client.get(reverse('home'))
        shop_url = reverse('shop')

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '>Fresh Fruits</h5>')
        self.assertContains(response, '>Tasty Fruits</h5>')
        self.assertContains(response, '>Exotic Vegetables</h5>')
        self.assertContains(
            response,
            'href="{}?category=fruits" aria-label="Shop fruit offers"'.format(
                shop_url
            ),
        )
        self.assertContains(
            response,
            'href="{}?category=vegetables" aria-label="Shop vegetable offers"'.format(
                shop_url
            ),
        )

    def test_homepage_product_tabs_show_shop_cards_and_category_view_more_links(self):
        for index in range(9):
            Products.objects.create(
                name='Homepage Fruit {}'.format(index),
                slug='homepage-fruit-{}'.format(index),
                category=Products.Category.FRUITS,
                description='Fresh fruit',
                image='products/images/homepage-fruit.jpg',
                price_per_kg='2.50',
                stock_quantity=10,
            )

        response = self.client.get(reverse('home'))

        self.assertEqual(response.status_code, 200)
        tabs = response.context['product_tabs']
        self.assertEqual(
            [tab['label'] for tab in tabs],
            ['All Products', 'Vegetables', 'Fruits'],
        )
        self.assertEqual(len(response.context['home_products']), 8)
        self.assertTrue(response.context['has_more_products'])
        self.assertContains(response, 'product-card-body')
        self.assertContains(
            response,
            '<form method="post" action="{}" class="add-to-cart-form">'.format(
                reverse(
                    'add_product_to_cart',
                    args=[response.context['home_products'][0].id],
                )
            ),
            html=False,
        )
        self.assertContains(
            response,
            'href="{}" class="btn featured-view-more'.format(reverse('shop')),
        )

        fruit_response = self.client.get(
            reverse('home'),
            {'category': Products.Category.FRUITS},
        )
        self.assertEqual(fruit_response.context['active_category'], 'fruits')
        self.assertTrue(fruit_response.context['has_more_products'])
        self.assertContains(
            fruit_response,
            'href="{}?category=fruits" class="btn featured-view-more'.format(
                reverse('shop')
            ),
        )
        self.assertNotContains(fruit_response, 'tab-4')
        self.assertNotContains(fruit_response, 'tab-5')

    def test_homepage_and_shop_only_show_available_in_stock_products(self):
        available_product = Products.objects.create(
            name='In Stock Apple',
            slug='in-stock-apple',
            description='Fresh apple',
            image='products/images/in-stock-apple.jpg',
            price_per_kg='2.50',
            stock_quantity=3,
        )
        Products.objects.create(
            name='Zero Stock Apple',
            slug='zero-stock-apple',
            description='Fresh apple',
            image='products/images/zero-stock-apple.jpg',
            price_per_kg='2.50',
            stock_quantity=0,
        )
        Products.objects.create(
            name='Unavailable Apple',
            slug='unavailable-apple',
            description='Fresh apple',
            image='products/images/unavailable-apple.jpg',
            price_per_kg='2.50',
            stock_quantity=3,
            is_available=False,
        )

        home_response = self.client.get(reverse('home'))
        shop_response = self.client.get(reverse('shop'))

        self.assertEqual(home_response.context['home_products'], [available_product])
        self.assertEqual(
            list(shop_response.context['catalog_items'].object_list),
            [available_product],
        )
        self.assertNotContains(home_response, 'Zero Stock Apple')
        self.assertNotContains(shop_response, 'Unavailable Apple')

    def test_homepage_hides_view_more_when_eight_products_fit(self):
        for index in range(4):
            Products.objects.create(
                name='Homepage Fruit {}'.format(index),
                slug='homepage-fruit-{}'.format(index),
                category=Products.Category.FRUITS,
                description='Fresh fruit',
                image='products/images/homepage-fruit.jpg',
                price_per_kg='2.50',
                stock_quantity=10,
            )
            Products.objects.create(
                name='Homepage Vegetable {}'.format(index),
                slug='homepage-vegetable-{}'.format(index),
                category=Products.Category.VEGETABLES,
                description='Fresh vegetable',
                image='products/images/homepage-vegetable.jpg',
                price_per_kg='1.50',
                stock_quantity=10,
            )

        response = self.client.get(reverse('home'))

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context['has_more_products'])
        self.assertNotContains(response, 'class="btn featured-view-more')

    def test_homepage_category_links_filter_products_on_the_server(self):
        fruit = Products.objects.create(
            name='Server Filter Fruit',
            slug='server-filter-fruit',
            category=Products.Category.FRUITS,
            description='Fresh fruit',
            image='products/images/server-filter-fruit.jpg',
            price_per_kg='2.50',
            stock_quantity=10,
        )
        Products.objects.create(
            name='Server Filter Vegetable',
            slug='server-filter-vegetable',
            category=Products.Category.VEGETABLES,
            description='Fresh vegetable',
            image='products/images/server-filter-vegetable.jpg',
            price_per_kg='1.50',
            stock_quantity=10,
        )

        response = self.client.get(
            reverse('home'),
            {'category': Products.Category.FRUITS},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['home_products'], [fruit])
        self.assertEqual(response.context['active_category'], 'fruits')
        self.assertContains(
            response,
            'href="/?category=fruits" aria-current="page"',
        )
        self.assertNotContains(response, 'data-bs-toggle="pill"')

    def test_homepage_search_submits_keywords_to_the_shop(self):
        response = self.client.get(reverse('home'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            '<form action="{}" method="get" class="position-relative mx-auto">'.format(
                reverse('shop')
            ),
        )
        self.assertContains(response, 'type="search" name="query"')
        self.assertContains(response, '>Search</button>')

    def test_homepage_carousel_links_to_each_shop_category(self):
        response = self.client.get(reverse('home'))

        self.assertEqual(response.status_code, 200)
        shop_url = reverse('shop')
        self.assertContains(
            response,
            'href="{}?category=fruits" class="carousel-image-link" aria-label="Shop fruits"'.format(
                shop_url
            ),
        )
        self.assertContains(
            response,
            'href="{}?category=vegetables" class="carousel-image-link" aria-label="Shop vegetables"'.format(
                shop_url
            ),
        )
        self.assertContains(response, '>Fruits</a>')
        self.assertContains(response, '>Vegetables</a>')
        self.assertNotContains(response, 'Vesitables')

    def test_homepage_renders_the_base_footer_once(self):
        response = self.client.get(reverse('home'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.content.decode().count(
                'class="container-fluid bg-dark text-white-50 footer'
            ),
            1,
        )
        self.assertContains(response, 'Freshness Delivered,')
        self.assertContains(response, 'GreenBasket')
        self.assertContains(
            response,
            '<a href="{}">\n                                <h1 class="text-primary mb-0">GreenBasket</h1>'.format(
                reverse('home')
            ),
        )
        self.assertContains(
            response,
            'Trusted by local families for handpicked, farm-fresh produce delivered quickly at honest, everyday affordable prices.',
        )
        self.assertContains(
            response,
            'href="{}"'.format(reverse('testimonials')),
        )
        self.assertContains(
            response,
            'href="{}">About Us</a>'.format(reverse('about')),
        )
        for label in ('Privacy Policy', 'Terms &amp; Condition', 'Return Policy'):
            self.assertContains(
                response,
                'href="{}">{}</a>'.format(reverse('terms_and_conditions'), label),
            )
        for label in ('Contact Us', 'FAQs &amp; Help'):
            self.assertContains(
                response,
                'href="{}">{}</a>'.format(reverse('contact'), label),
            )
        for label, route in (
            ('My Account', 'profile'),
            ('Shop details', 'shop_detail'),
            ('Shopping Cart', 'showcart'),
            ('Wishlist', 'wishlist_page'),
            ('Order History', 'orders'),
        ):
            self.assertContains(
                response,
                'href="{}">{}</a>'.format(reverse(route), label),
            )
        self.assertContains(
            response,
            'href="{}">Contact</a></h4>'.format(reverse('contact')),
        )
        self.assertContains(
            response,
            'href="{}">Account</a></h4>'.format(reverse('profile')),
        )
        self.assertNotContains(response, 'International Orders')
        for logo in ('upi', 'rupay', 'razorpay'):
            self.assertContains(
                response,
                'src="/static/img/payment-logos/{}-logo.png"'.format(logo),
            )
        for label in ('UPI', 'RuPay', 'Razorpay'):
            self.assertContains(response, 'alt="{}"'.format(label))
        self.assertContains(response, 'class="footer-payment-logos')
        self.assertNotContains(response, 'img/payment.png')
        self.assertContains(
            response,
            '<a href="{}"><i class="fas fa-copyright text-light me-2"></i>GreenBasket</a>'.format(
                reverse('home')
            ),
        )
        self.assertContains(response, 'href="https://github.com"')
        self.assertContains(response, 'fab fa-github')
        self.assertContains(response, 'Rajdeep Paul Chowdhury')
        self.assertContains(response, 'Designed &amp; Developed By')
        for social_url in (
            'https://twitter.com/',
            'https://facebook.com/',
            'https://youtube.com/',
            'https://linkedin.com/',
            'https://github.com/',
        ):
            self.assertContains(response, 'href="{}"'.format(social_url))
        self.assertContains(
            response,
            '<p>Address: Sector V, Salt Lake, Kolkata, West Bengal, India</p>',
        )
        self.assertContains(response, '<p>Email: Example@gmail.com</p>')
        self.assertContains(response, '<p>Phone: +0123 4567 8910</p>')

    def test_testimonials_page_renders(self):
        response = self.client.get(reverse('testimonials'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Our Testimonial')
        self.assertContains(response, 'Our Client Saying!')
        self.assertContains(
            response,
            'class="container-fluid testimonial page-content-bg py-5"',
        )
        self.assertContains(response, 'Customer testimonials will appear here soon.')


class TestimonialPageTests(TestCase):
    def test_testimonial_fields_and_rating_render_from_model(self):
        Testimonial.objects.create(
            name='Jamie Green',
            profession='Local farmer',
            rating=3,
            comment='Fresh produce delivered on time.',
            image='testimonials/images/jamie.png',
        )

        response = self.client.get(reverse('testimonials'))
        content = response.content.decode()

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Jamie Green')
        self.assertContains(response, 'Local farmer')
        self.assertContains(response, 'Fresh produce delivered on time.')
        self.assertContains(response, 'src="/media/testimonials/images/jamie.png"')
        self.assertContains(response, 'aria-label="3 out of 5 stars"')
        self.assertContains(response, 'owl-carousel owl-theme testimonial-carousel')
        self.assertEqual(content.count('class="fas fa-star text-primary"'), 3)
        self.assertEqual(content.count('class="fas fa-star"'), 2)


class ModelValidationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='validation-user')
        self.product = Products.objects.create(
            name='Apple',
            slug='validation-apple',
            description='Fresh apple',
            image='products/images/apple.jpg',
            price_per_kg='2.50',
            stock_quantity=10,
        )
        self.payment = Payment.objects.create(user=self.user, amount=10)

    def test_customer_requires_exact_digit_counts_and_valid_email(self):
        customer_data = {
            'user': self.user,
            'first_name': 'Test',
            'last_name': 'Customer',
            'address': '123 Main Street',
            'town_city': 'Bengaluru',
            'state': 'KA',
            'pincode': '560001',
            'mobile': '9876543210',
            'email': 'test@example.com',
        }
        Customer(**customer_data).full_clean()

        for field, value in (
            ('pincode', '56001'),
            ('pincode', '56A001'),
            ('mobile', '987654321'),
            ('mobile', '987654321A'),
            ('email', 'not-an-email'),
        ):
            with self.subTest(field=field, value=value):
                invalid_data = dict(customer_data, **{field: value})
                with self.assertRaises(ValidationError):
                    Customer(**invalid_data).full_clean()

    def test_cart_and_order_quantities_allow_admin_limit_of_ten_only(self):
        CartItem(
            user=self.user,
            product=self.product,
            quantity=10,
        ).full_clean()
        OrderPlaced(
            user=self.user,
            product=self.product,
            payment=self.payment,
            quantity=10,
        ).full_clean()

        for instance in (
            CartItem(user=self.user, product=self.product, quantity=11),
            OrderPlaced(
                user=self.user,
                product=self.product,
                payment=self.payment,
                quantity=11,
            ),
        ):
            with self.subTest(model=type(instance).__name__):
                with self.assertRaises(ValidationError):
                    instance.full_clean()

    def test_product_rating_is_capped_at_five(self):
        self.product.rating = '5.0'
        self.product.full_clean()

        self.product.rating = '5.1'
        with self.assertRaises(ValidationError):
            self.product.full_clean()

    def test_testimonial_comment_is_limited_to_seventy_words(self):
        testimonial = Testimonial(
            name='Test',
            profession='Customer',
            rating=5,
            comment='word ' * 70,
            image='testimonials/test.png',
        )
        testimonial.full_clean()

        testimonial.comment = 'word ' * 71
        with self.assertRaises(ValidationError):
            testimonial.full_clean()

    def test_order_and_payment_have_readable_labels(self):
        order = OrderPlaced(
            user=self.user,
            product=self.product,
            payment=self.payment,
            quantity=2,
        )

        self.assertIn('Apple x2', str(order))
        self.assertIn('Online payment for validation-user', str(self.payment))


class AdminBrandingTests(TestCase):
    def test_admin_login_uses_company_branding(self):
        response = self.client.get(reverse('admin:login'))

        self.assertContains(response, 'Green Basket | Django administration')


class CartAdminQuantityTests(TestCase):
    def test_admin_can_edit_cart_quantity_up_to_ten(self):
        admin_user = User.objects.create_superuser(
            username='cart-admin',
            email='cart-admin@example.com',
            password='test-password',
        )
        product = Products.objects.create(
            name='Apple',
            slug='admin-cart-apple',
            description='Fresh apple',
            image='products/images/apple.jpg',
            price_per_kg='2.50',
            stock_quantity=10,
        )
        cart_item = CartItem.objects.create(
            user=admin_user,
            product=product,
            quantity=1,
        )
        self.client.force_login(admin_user)

        response = self.client.post(
            reverse('admin:ecommerce_cartitem_change', args=[cart_item.pk]),
            {
                'product': product.pk,
                'quantity': 10,
                'user': admin_user.pk,
                '_save': 'Save',
            },
        )

        cart_item.refresh_from_db()
        self.assertEqual(response.status_code, 302)
        self.assertEqual(cart_item.quantity, 10)


class TestimonialAdminTests(TestCase):
    def test_admin_can_upload_testimonial_image(self):
        admin_user = User.objects.create_superuser(
            username='testimonial-admin',
            email='testimonial-admin@example.com',
            password='test-password',
        )
        self.client.force_login(admin_user)

        image_buffer = BytesIO()
        Image.new('RGB', (8, 8), color='green').save(image_buffer, format='PNG')
        uploaded_image = SimpleUploadedFile(
            'testimonial.png',
            image_buffer.getvalue(),
            content_type='image/png',
        )

        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                response = self.client.post(
                    reverse('admin:ecommerce_testimonial_add'),
                    {
                        'name': 'Jamie Green',
                        'profession': 'Local farmer',
                        'rating': '4',
                        'comment': 'Fresh produce delivered on time.',
                        'image': uploaded_image,
                        '_save': 'Save',
                    },
                    follow=True,
                )

                testimonial = Testimonial.objects.get(name='Jamie Green')
                self.assertEqual(response.status_code, 200)
                self.assertEqual(testimonial.rating, 4)
                self.assertTrue(
                    testimonial.image.storage.exists(testimonial.image.name)
                )


class StaticInfoPageTests(TestCase):
    def test_about_and_terms_pages_use_contact_background_and_render(self):
        about_response = self.client.get(reverse('about'))
        terms_response = self.client.get(reverse('terms_and_conditions'))

        self.assertEqual(about_response.status_code, 200)
        for about_text in (
            'About Us',
            'Welcome to GreenBasket, your trusted online destination for fresh, handpicked fruits and vegetables delivered straight to your doorstep.',
            'Our story',
            'We started GreenBasket with a simple goal: to make daily grocery shopping effortless while bringing farm-fresh produce to local households without the hassle of crowded markets.',
            'Farm-to-home freshness',
            'We partner closely with trusted local farmers and growers to source crisp, seasonal fruits and vegetables every morning, ensuring maximum freshness in every order.',
            'Quality you can trust',
            'Every item is carefully sorted, cleaned, and hygienically packed before dispatch so your family gets only the best produce at honest, everyday prices.',
            'Why shop with us',
            'From easy online ordering to prompt doorstep delivery, we focus on saving your time while keeping healthy, wholesome food within easy reach.',
            'Our promise',
            'Your satisfaction matters most to us. If an item ever falls short of your expectations, our support team is always ready to make it right.',
            'Get in touch',
            'Have a question, feedback, or a special request? Reach out to us anytime through our',
            'page—we would love to hear from you.',
        ):
            self.assertContains(about_response, about_text)
        self.assertContains(
            about_response,
            'class="auto-scroll-panel" role="region" tabindex="0"',
        )
        self.assertContains(about_response, 'aria-hidden="true"')
        self.assertEqual(
            about_response.content.decode().count('Welcome to GreenBasket'),
            2,
        )
        self.assertContains(
            about_response,
            'class="container-fluid page-content-bg py-5 about-page"',
        )
        self.assertEqual(terms_response.status_code, 200)
        for policy_text in (
            'Terms, Privacy &amp; Return Policy',
            'These policies apply when you browse GreenBasket',
            'Products and availability',
            'Website prices apply at checkout.',
            'Delivery and cancellations',
            'within 4 hours with a photo.',
            'Refund processing',
            'Privacy and data use',
            'Website use and updates',
        ):
            self.assertContains(terms_response, policy_text)
        self.assertContains(
            terms_response,
            'class="auto-scroll-panel" role="region" tabindex="0"',
        )
        self.assertContains(terms_response, 'aria-hidden="true"')
        self.assertEqual(
            terms_response.content.decode().count('Products and availability'),
            2,
        )
        self.assertContains(
            terms_response,
            'class="container-fluid page-content-bg py-5 terms-page"',
        )


class ProfilePageTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='profile-customer',
            password='password',
            first_name='Taylor',
            last_name='Customer',
            email='taylor@example.com',
        )
        self.customer = Customer.objects.create(
            user=self.user,
            first_name='Taylor',
            last_name='Customer',
            address='42 Market Street',
            town_city='Bengaluru',
            state='KA',
            pincode='560001',
            mobile='9876543210',
            email='taylor@example.com',
            order_notes='Existing checkout note.',
        )

    def test_profile_requires_authentication(self):
        response = self.client.get(reverse('profile'))

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('profile'), response['Location'])

    def test_profile_prefills_and_updates_the_saved_customer(self):
        self.client.force_login(self.user)

        response = self.client.get(reverse('profile'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            'class="container-fluid page-content-bg py-5 profile-page"',
        )
        self.assertEqual(response.context['form']['address'].value(), '42 Market Street')
        self.assertNotIn('order_notes', response.context['form'].fields)
        self.assertContains(response, 'href="{}"'.format(reverse('profile')))

        response = self.client.post(
            reverse('profile'),
            {
                'first_name': 'Riley',
                'last_name': 'Green',
                'address': '99 Orchard Road',
                'town_city': 'Kolkata',
                'state': 'WB',
                'pincode': '700001',
                'mobile': '9876543210',
                'email': 'riley@example.com',
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], reverse('profile'))
        self.customer.refresh_from_db()
        self.assertEqual(self.customer.first_name, 'Riley')
        self.assertEqual(self.customer.last_name, 'Green')
        self.assertEqual(self.customer.email, 'riley@example.com')
        self.assertEqual(self.customer.address, '99 Orchard Road')
        self.assertEqual(self.customer.town_city, 'Kolkata')
        self.assertEqual(self.customer.order_notes, 'Existing checkout note.')
        self.assertEqual(Customer.objects.filter(user=self.user).count(), 1)

        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, 'Riley')
        self.assertEqual(self.user.last_name, 'Green')
        self.assertEqual(self.user.email, 'riley@example.com')

        response = self.client.get(reverse('profile'))
        self.assertContains(response, 'Your profile has been updated.')

    def test_profile_creation_prefills_account_name_and_email(self):
        user = User.objects.create_user(
            username='new-profile-customer',
            password='password',
            first_name='Jamie',
            last_name='Shopper',
            email='jamie@example.com',
        )
        self.client.force_login(user)

        response = self.client.get(reverse('profile'))

        self.assertEqual(response.context['form']['first_name'].value(), 'Jamie')
        self.assertEqual(response.context['form']['email'].value(), 'jamie@example.com')

        self.client.post(
            reverse('profile'),
            {
                'first_name': 'Jamie',
                'last_name': 'Shopper',
                'address': '1 Fruit Lane',
                'town_city': 'Delhi',
                'state': 'DL',
                'pincode': '110001',
                'mobile': '9876543211',
                'email': 'jamie@example.com',
            },
        )

        self.assertTrue(
            Customer.objects.filter(user=user, address='1 Fruit Lane').exists()
        )

    def test_profile_uploads_and_displays_photo(self):
        self.client.force_login(self.user)
        image_buffer = BytesIO()
        Image.new('RGB', (8, 8), color='green').save(image_buffer, format='PNG')
        photo = SimpleUploadedFile(
            'profile.png',
            image_buffer.getvalue(),
            content_type='image/png',
        )

        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                response = self.client.post(
                    reverse('profile'),
                    {
                        'first_name': 'Taylor',
                        'last_name': 'Customer',
                        'address': '42 Market Street',
                        'town_city': 'Bengaluru',
                        'state': 'KA',
                        'pincode': '560001',
                        'mobile': '9876543210',
                        'email': 'taylor@example.com',
                        'profile_image': photo,
                    },
                )

                self.assertEqual(response.status_code, 302)
                self.customer.refresh_from_db()
                self.assertTrue(self.customer.profile_image.name.startswith('customers/profile/'))

                response = self.client.get(reverse('profile'))

        self.assertContains(response, self.customer.profile_image.url)


class ShopDetailPageTests(TestCase):
    def setUp(self):
        self.product = Products.objects.create(
            name='Apple',
            slug='apple',
            description='Fresh apple',
            image='products/images/apple.jpg',
            price_per_kg='2.50',
            stock_quantity=10,
        )

    def test_shop_detail_route_renders_existing_template(self):
        response = self.client.get(reverse('shop_detail'))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'ecommerce/shop-detail.html')
        self.assertContains(response, 'id="navbarCollapse"')
        self.assertContains(response, 'class="container-fluid bg-dark text-white-50 footer')
        self.assertContains(response, 'Subscribe Now')
        self.assertContains(response, 'Why People Like us!')
        self.assertContains(response, 'Payment Accepted')
        self.assertContains(response, 'HTML Codex')
        self.assertContains(response, self.product.name)
        self.assertContains(response, self.product.image.url)
        self.assertNotContains(response, 'name="query"')
        self.assertNotContains(response, 'shop-detail-category-')
        self.assertNotContains(response, '>Categories</h4>', html=False)
        self.assertContains(response, 'Featured products')
        self.assertContains(response, 'img/banner-fruits.jpg')
        self.assertNotContains(response, 'id="wishlist-csrf"')
        self.assertNotContains(response, 'data-wishlist-url=')
        self.assertNotContains(response, 'class="wish_list')

    def test_shop_detail_does_not_render_out_of_stock_products(self):
        out_of_stock = Products.objects.create(
            name='Out of Stock Pear',
            slug='out-of-stock-pear',
            description='Fresh pear',
            image='products/images/out-of-stock-pear.jpg',
            price_per_kg='3.00',
            stock_quantity=0,
        )

        response = self.client.get(
            reverse('shop_detail_product', args=[out_of_stock.slug])
        )

        self.assertEqual(response.status_code, 404)

    def test_shop_detail_without_available_products_returns_not_found(self):
        self.product.stock_quantity = 0
        self.product.save(update_fields=['stock_quantity'])

        response = self.client.get(reverse('shop_detail'))

        self.assertEqual(response.status_code, 404)

    def test_navbar_logo_links_to_home(self):
        response = self.client.get(reverse('shop_detail'))

        self.assertContains(
            response,
            'href="{}" class="navbar-brand"'.format(reverse('home')),
        )

    def test_navbar_keyword_search_submits_to_shop_and_filters_results(self):
        other_product = Products.objects.create(
            name='Pear',
            slug='pear',
            description='Fresh pear',
            image='products/images/pear.jpg',
            price_per_kg='3.00',
            stock_quantity=10,
        )

        page_response = self.client.get(reverse('shop_detail'))

        self.assertContains(page_response, 'method="get"')
        self.assertContains(
            page_response,
            'action="{}"'.format(reverse('shop')),
        )
        self.assertContains(page_response, 'name="query"')

        search_response = self.client.get(reverse('shop'), {'query': 'apple'})

        self.assertEqual(search_response.status_code, 200)
        self.assertEqual(
            list(search_response.context['catalog_items']),
            [self.product],
        )
        self.assertNotIn(other_product, search_response.context['catalog_items'])

    def test_navbar_bag_icon_links_to_cart_and_my_orders_requires_login(self):
        response = self.client.get(reverse('shop_detail'))
        html = response.content.decode()

        self.assertIn(
            '<a href="{}" class="position-relative my-auto" aria-label="Shopping cart">'.format(
                reverse('showcart')
            ),
            html,
        )
        self.assertNotContains(response, 'Shop Cart')
        self.assertNotContains(response, '>My Orders</a>')
        self.assertNotIn(
            'style="top: -5px; left: 15px; height: 20px; min-width: 20px;"',
            html,
        )

        cart_response = self.client.get(reverse('showcart'))

        self.assertRedirects(
            cart_response,
            '{}?next={}'.format(reverse('login'), reverse('showcart')),
        )
        orders_response = self.client.get(reverse('orders'))
        self.assertRedirects(
            orders_response,
            '{}?next={}'.format(reverse('login'), reverse('orders')),
        )

        user = User.objects.create_user(username='cart-customer', password='password')
        self.client.force_login(user)

        response = self.client.get(reverse('shop_detail'))
        html = response.content.decode()

        self.assertIn(
            '<a href="{}" class="position-relative my-auto" aria-label="Shopping cart">'.format(
                reverse('showcart')
            ),
            html,
        )
        self.assertContains(
            response,
            '<a href="{}" class="nav-item nav-link">My Orders</a>'.format(
                reverse('orders')
            ),
        )
        self.assertLess(html.index('>Wishlist</a>'), html.index('>My Orders</a>'))
        self.assertLess(html.index('>My Orders</a>'), html.index('>Contact</a>'))
        self.assertNotIn('Shop Cart', html)
        self.assertNotIn(
            'style="top: -5px; left: 15px; height: 20px; min-width: 20px;"',
            html,
        )

        CartItem.objects.create(user=user, product=self.product, quantity=1)
        response = self.client.get(reverse('shop_detail'))

        self.assertContains(
            response,
            'style="top: -5px; left: 15px; height: 20px; min-width: 20px;">1</span>',
        )

    def test_product_detail_uses_product_fields(self):
        self.product.price = Decimal('70.00')
        self.product.min_weight = Decimal('100.00')
        self.product.min_weight_unit = Products.WeightUnit.GRAMS
        self.product.country_of_origin = 'India'
        self.product.quality = 'Organic'
        self.product.quality_check = 'Passed'
        self.product.save()

        response = self.client.get(
            reverse('shop_detail_product', args=[self.product.slug])
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['product'], self.product)
        self.assertContains(response, 'Rs. 70.00 / 100 gm')
        self.assertContains(response, 'Price per kg: Rs. 700.00')
        self.assertContains(response, 'Minimum weight')
        self.assertContains(response, 'India')
        self.assertContains(response, 'Organic')
        self.assertContains(response, 'Passed')
        self.assertNotContains(response, 'Brocoli')

    def test_price_per_kg_is_recalculated_when_weight_changes(self):
        self.product.price = Decimal('35.00')
        self.product.min_weight = Decimal('0.50')
        self.product.min_weight_unit = Products.WeightUnit.KILOGRAMS
        self.product.save(
            update_fields=['price', 'min_weight', 'min_weight_unit']
        )

        self.product.refresh_from_db()

        self.assertEqual(self.product.price_per_kg, Decimal('70.00'))

    def test_review_sort_menu_preserves_selected_sort_and_get_values(self):
        response = self.client.get(
            reverse('shop_detail_product', args=[self.product.slug]),
            {'tab': 'reviews', 'sort': 'rating'},
        )

        self.assertEqual(response.context['review_sort'], 'rating')
        self.assertContains(response, 'data-bs-toggle="dropdown"')
        self.assertContains(response, 'name="sort" value="recent"')
        self.assertContains(response, 'name="sort" value="rating"')
        self.assertContains(response, 'aria-current="true"')

    def test_product_detail_image_links_back_to_its_django_detail_route(self):
        response = self.client.get(
            reverse('shop_detail_product', args=[self.product.slug])
        )

        self.assertContains(
            response,
            '<a href="{}">'.format(
                reverse('shop_detail_product', args=[self.product.slug])
            ),
            html=False,
        )

    def test_product_detail_renders_quantity_controls_and_add_form(self):
        user = User.objects.create_user(username='detail-customer', password='password')
        self.client.force_login(user)

        response = self.client.get(
            reverse('shop_detail_product', args=[self.product.slug])
        )

        self.assertContains(
            response,
            'action="{}"'.format(
                reverse('add_product_to_cart', args=[self.product.id])
            ),
        )
        self.assertContains(response, 'name="quantity" value="1"')
        self.assertNotContains(response, 'aria-label="Increase quantity"')
        self.assertNotContains(response, 'aria-label="Decrease quantity"')
        self.assertContains(response, 'Add to cart')
        self.assertNotContains(response, 'class="wish_list')

    def test_product_detail_shows_cart_quantity_controls_after_adding_product(self):
        user = User.objects.create_user(username='detail-cart-customer', password='password')
        self.client.force_login(user)
        detail_url = reverse('shop_detail_product', args=[self.product.slug])

        empty_response = self.client.get(detail_url)
        self.assertNotContains(empty_response, 'aria-label="Quantity"')

        CartItem.objects.create(user=user, product=self.product, quantity=3)
        response = self.client.get(detail_url)

        self.assertContains(
            response,
            '<output class="shop-detail-quantity-value" aria-label="Quantity">3</output>',
        )
        self.assertContains(
            response,
            'action="{}"'.format(
                reverse('increase_cart_item', args=[self.product.id])
            ),
        )
        self.assertContains(
            response,
            'action="{}"'.format(
                reverse('decrease_cart_item', args=[self.product.id])
            ),
        )

    def test_product_detail_quantity_buttons_change_cart_and_return_to_detail(self):
        user = User.objects.create_user(username='detail-quantity-customer', password='password')
        self.client.force_login(user)
        cart_item = CartItem.objects.create(
            user=user,
            product=self.product,
            quantity=2,
        )
        detail_url = reverse('shop_detail_product', args=[self.product.slug])

        increase_response = self.client.post(
            reverse('increase_cart_item', args=[self.product.id]),
            {'return_url': detail_url},
        )
        cart_item.refresh_from_db()
        self.assertEqual(cart_item.quantity, 3)
        self.assertRedirects(increase_response, detail_url)

        decrease_response = self.client.post(
            reverse('decrease_cart_item', args=[self.product.id]),
            {'return_url': detail_url},
        )
        cart_item.refresh_from_db()
        self.assertEqual(cart_item.quantity, 2)
        self.assertRedirects(decrease_response, detail_url)

    def test_product_detail_plus_at_limit_shows_message_without_changing_quantity(self):
        user = User.objects.create_user(username='detail-limit-customer', password='password')
        self.client.force_login(user)
        CartItem.objects.create(user=user, product=self.product, quantity=5)
        detail_url = reverse('shop_detail_product', args=[self.product.slug])

        response = self.client.post(
            reverse('increase_cart_item', args=[self.product.id]),
            {'return_url': detail_url},
            follow=True,
        )

        self.assertContains(
            response,
            'Maximum 5 items can be added to the cart for this product.',
        )
        self.assertEqual(
            CartItem.objects.get(user=user, product=self.product).quantity,
            5,
        )

    def test_review_form_uses_django_radio_stars(self):
        user = User.objects.create_user(username='star-reviewer', password='password')
        self.client.force_login(user)

        response = self.client.get(
            reverse('shop_detail_product', args=[self.product.slug])
        )
        rendered = response.content.decode()

        self.assertContains(response, 'class="shop-detail-review-form"')
        self.assertContains(response, 'role="radiogroup"')
        self.assertEqual(rendered.count('type="radio"'), 5)
        self.assertNotContains(response, 'Select a rating')
        self.assertNotContains(response, 'id="id_rating" class="form-select')
        self.assertContains(response, 'rows="2"')

    def test_product_reviews_are_paginated_two_per_page_and_sortable(self):
        reviews = []
        for index, rating in enumerate([2, 5, 4], start=1):
            user = User.objects.create_user(
                username='reviewer-{}'.format(index),
                password='password',
            )
            reviews.append(
                ProductReview.objects.create(
                    product=self.product,
                    user=user,
                    rating=rating,
                    comment='Review {}'.format(index),
                )
            )

        response = self.client.get(
            reverse('shop_detail_product', args=[self.product.slug]),
            {'page': 1, 'sort': 'rating', 'tab': 'reviews'},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['review_page'].paginator.count, 3)
        self.assertEqual(len(response.context['review_page'].object_list), 2)
        rendered = response.content.decode()
        self.assertLess(rendered.index('Review 2'), rendered.index('Review 3'))
        self.assertNotContains(response, 'Review 1')
        self.assertContains(response, 'page=2&amp;sort=rating&amp;tab=reviews')

        response = self.client.get(
            reverse('shop_detail_product', args=[self.product.slug]),
            {'page': 2, 'sort': 'rating', 'tab': 'reviews'},
        )
        self.assertEqual(len(response.context['review_page'].object_list), 1)
        self.assertContains(response, 'Review 1')

    def test_signed_in_user_can_submit_and_update_a_product_review(self):
        user = User.objects.create_user(username='reviewer', password='password')
        self.client.force_login(user)
        detail_url = reverse('shop_detail_product', args=[self.product.slug])

        response = self.client.post(
            detail_url,
            {'rating': 5, 'comment': 'Fresh and delicious.'},
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response['Location'],
            '{}?tab=reviews'.format(detail_url),
        )
        review = ProductReview.objects.get(product=self.product, user=user)
        self.assertEqual(review.rating, 5)
        self.assertEqual(review.comment, 'Fresh and delicious.')

        response = self.client.post(
            detail_url,
            {'rating': 4, 'comment': 'Updated review.'},
        )

        self.assertEqual(response.status_code, 302)
        review.refresh_from_db()
        self.assertEqual(ProductReview.objects.filter(product=self.product).count(), 1)
        self.assertEqual(review.rating, 4)
        self.assertEqual(review.comment, 'Updated review.')

    def test_signed_in_user_can_submit_a_star_only_product_review(self):
        user = User.objects.create_user(username='star-only-reviewer', password='password')
        self.client.force_login(user)

        response = self.client.post(
            reverse('shop_detail_product', args=[self.product.slug]),
            {'rating': 5},
        )

        self.assertEqual(response.status_code, 302)
        review = ProductReview.objects.get(product=self.product, user=user)
        self.assertEqual(review.rating, 5)
        self.assertEqual(review.comment, '')

    def test_product_review_rejects_ratings_outside_the_one_to_five_range(self):
        user = User.objects.create_user(username='invalid-reviewer', password='password')
        self.client.force_login(user)

        response = self.client.post(
            reverse('shop_detail_product', args=[self.product.slug]),
            {'rating': 6, 'comment': 'Invalid rating.'},
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(ProductReview.objects.filter(product=self.product).exists())
        self.assertIn('rating', response.context['review_form'].errors)
        self.assertFalse(response.context['show_reviews'])

    def test_navbar_wishlist_link_opens_the_signed_in_users_wishlist(self):
        user = User.objects.create_user(username='wishlist-page-customer', password='password')
        WishlistItem.objects.create(user=user, product=self.product)
        self.client.force_login(user)

        response = self.client.get(reverse('wishlist_page'))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'ecommerce/wishlist.html')
        self.assertContains(response, self.product.name)
        self.assertContains(
            response,
            'href="{}" class="nav-item nav-link">Wishlist</a>'.format(
                reverse('wishlist_page')
            ),
            html=False,
        )

    def test_shop_detail_has_no_wishlist_controls_even_for_wishlisted_products(self):
        user = User.objects.create_user(username='wishlist-customer', password='password')
        WishlistItem.objects.create(user=user, product=self.product)
        self.client.force_login(user)

        response = self.client.get(
            reverse('shop_detail_product', args=[self.product.slug])
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'data-wishlist-url=')
        self.assertNotContains(response, 'class="wish_list')
        self.assertNotIn('wishlist_product_ids', response.context)

    def test_related_products_only_show_products_in_the_same_category(self):
        same_category_product = Products.objects.create(
            name='Pear',
            slug='pear',
            category=Products.Category.FRUITS,
            description='Fresh pear',
            image='products/images/pear.jpg',
            price_per_kg='3.00',
            stock_quantity=10,
        )
        other_category_product = Products.objects.create(
            name='Carrot',
            slug='carrot',
            category=Products.Category.VEGETABLES,
            description='Fresh carrot',
            image='products/images/carrot.jpg',
            price_per_kg='1.50',
            stock_quantity=10,
        )

        response = self.client.get(
            reverse('shop_detail_product', args=[self.product.slug])
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            list(response.context['related_products']),
            [same_category_product],
        )
        self.assertNotIn(self.product, response.context['related_products'])
        self.assertNotIn(
            other_category_product,
            response.context['related_products'],
        )

    def test_featured_products_are_loaded_from_the_catalog(self):
        featured_product = Products.objects.create(
            name='Featured Pear',
            slug='featured-pear',
            description='A featured pear',
            image='products/images/featured-pear.jpg',
            price_per_kg='3.00',
            stock_quantity=10,
            is_featured=True,
        )

        response = self.client.get(reverse('shop_detail'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            list(response.context['featured_products']),
            [featured_product],
        )
        self.assertContains(response, featured_product.name)

    def test_shop_detail_featured_products_are_limited_to_seven(self):
        for index in range(8):
            Products.objects.create(
                name='Featured {}'.format(index + 1),
                slug='featured-{}'.format(index + 1),
                description='Featured product',
                image='products/images/featured-{}.jpg'.format(index + 1),
                price_per_kg='3.00',
                stock_quantity=10,
                is_featured=True,
            )

        response = self.client.get(reverse('shop_detail'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context['featured_products']), 7)
        self.assertNotContains(response, 'Big Banana')

    def test_shop_product_image_links_to_shop_detail_page(self):
        response = self.client.get(reverse('shop'))
        self.assertEqual(
            response.content.decode().count(
                'class="container-fluid bg-dark text-white-50 footer'
            ),
            1,
        )
        self.assertRegex(
            response.content.decode(),
            r'<a href="{}">\s*<img src="{}"'.format(
                re.escape(
                    reverse('shop_detail_product', args=[self.product.slug])
                ),
                re.escape(self.product.image.url),
            ),
        )

    def test_related_product_add_is_saved_and_image_opens_product_detail(self):
        related_product = Products.objects.create(
            name='Pear',
            slug='pear',
            description='Fresh pear',
            image='products/images/pear.jpg',
            price_per_kg='3.00',
            stock_quantity=10,
        )
        user = User.objects.create_user(username='related-customer', password='password')
        self.client.force_login(user)

        response = self.client.get(
            reverse('shop_detail_product', args=[self.product.slug])
        )
        add_url = reverse('add_product_to_cart', args=[related_product.id])
        related_detail_url = reverse(
            'shop_detail_product',
            args=[related_product.slug],
        )
        return_url = reverse('shop_detail_product', args=[self.product.slug])

        self.assertContains(
            response,
            'method="post"',
        )
        self.assertContains(response, 'action="{}"'.format(add_url))
        self.assertContains(
            response,
            'name="return_url" value="{}"'.format(return_url),
        )
        self.assertRegex(
            response.content.decode(),
            r'<a href="{}">\s*<img src="{}"'.format(
                re.escape(related_detail_url),
                re.escape(related_product.image.url),
            ),
        )
        self.assertContains(response, 'Add to cart')

        add_response = self.client.post(add_url, {'return_url': return_url})

        self.assertEqual(add_response.status_code, 302)
        self.assertEqual(add_response['Location'], return_url)
        cart_item = CartItem.objects.get(user=user, product=related_product)
        self.assertEqual(cart_item.quantity, 1)

        refreshed_page = self.client.get(add_response['Location'])
        self.assertContains(refreshed_page, 'Added to cart')
        cart_item.refresh_from_db()
        self.assertEqual(cart_item.quantity, 1)
        refreshed_page = self.client.get(add_response['Location'])
        self.assertContains(refreshed_page, 'Added to cart')
        cart_item.refresh_from_db()
        self.assertEqual(cart_item.quantity, 1)


class ShopCatalogTests(TestCase):
    def create_product(
        self,
        name,
        category,
        price,
        rating='0',
        is_featured=False,
    ):
        slug = name.lower().replace(' ', '-')
        return Products.objects.create(
            name=name,
            slug=slug,
            category=category,
            description='Fresh product',
            image='products/images/{}.jpg'.format(slug),
            price_per_kg=price,
            stock_quantity=10,
            rating=rating,
            is_featured=is_featured,
        )

    def test_apply_filter_combines_category_and_max_price(self):
        apple = self.create_product(
            'Apple', Products.Category.FRUITS, '2.00'
        )
        self.create_product('Pear', Products.Category.FRUITS, '4.00')
        self.create_product('Carrot', Products.Category.VEGETABLES, '1.00')

        response = self.client.get(
            reverse('shop'),
            {'category': ['fruits'], 'rangeInput': '3'},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context['catalog_items']), [apple])
        self.assertEqual(response.context['selected_categories'], ['fruits'])
        self.assertContains(response, '<body class="shop-page">')
        self.assertContains(response, 'shop-heading-row')
        self.assertContains(response, 'id="fruitform"')
        self.assertContains(response, 'Apply Filter')
        self.assertNotContains(response, '&laquo;')
        self.assertNotContains(response, '&raquo;')
        self.assertNotContains(response, 'shop-keyword-search')
        self.assertContains(response, 'banner-fruits.jpg')
        self.assertContains(response, 'alt="Fresh fruit assortment"')

    def test_invalid_price_filter_does_not_break_shop_page(self):
        self.create_product('Apple', Products.Category.FRUITS, '2.00')

        response = self.client.get(
            reverse('shop'),
            {'rangeInput': 'not-a-price'},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context['catalog_items']), 1)
        self.assertEqual(response.context['selected_price'], '0')

    def test_pagination_arrows_only_show_when_an_adjacent_page_exists(self):
        for index in range(7):
            self.create_product(
                'Product {}'.format(index + 1),
                Products.Category.FRUITS,
                '2.00',
            )

        first_page = self.client.get(reverse('shop'), {'page': '1'})
        last_page = self.client.get(reverse('shop'), {'page': '2'})

        self.assertNotContains(first_page, '&laquo;')
        self.assertContains(first_page, '&raquo;')
        self.assertContains(first_page, 'Go to last page, page 2')
        self.assertContains(first_page, '>Last</button>')
        self.assertContains(
            first_page,
            'aria-label="Go to last page, page 2"',
        )
        self.assertContains(last_page, '&laquo;')
        self.assertNotContains(last_page, '&raquo;')

    def test_sort_options_apply_rating_price_and_alphabetical_order(self):
        apple = self.create_product(
            'Apple', Products.Category.FRUITS, '2.00', rating='3.0'
        )
        pear = self.create_product(
            'Pear', Products.Category.FRUITS, '4.00', rating='4.8'
        )
        carrot = self.create_product(
            'Carrot', Products.Category.VEGETABLES, '1.00', rating='4.1'
        )

        sort_cases = (
            ('rating', [pear, carrot, apple], 'Rating (5 star first)'),
            ('price_high', [pear, apple, carrot], 'Price high to low'),
            ('price_low', [carrot, apple, pear], 'Price low to high'),
            ('alphabetical', [apple, carrot, pear], 'Alphabetically'),
        )
        for sort_value, expected_products, expected_label in sort_cases:
            with self.subTest(sort=sort_value):
                response = self.client.get(
                    reverse('shop'),
                    {'sort': sort_value},
                )

                self.assertEqual(
                    list(response.context['catalog_items']),
                    expected_products,
                )
                self.assertEqual(
                    response.context['sort_label'],
                    expected_label,
                )

    def test_view_more_shows_featured_products_as_shop_cards(self):
        featured = [
            self.create_product(
                'Featured {}'.format(index),
                Products.Category.FRUITS,
                '2.00',
                is_featured=True,
            )
            for index in range(1, 4)
        ]

        first_response = self.client.get(reverse('shop'))
        sidebar_products = list(first_response.context['featured_products'])

        self.assertEqual(len(sidebar_products), 3)
        self.assertContains(first_response, 'View More')
        self.assertIn('featured=1', first_response.context['featured_more_url'])
        self.assertContains(
            first_response,
            '<a href="{}" class="featured-product-image">'.format(
                reverse(
                    'shop_detail_product',
                    args=[sidebar_products[0].slug],
                )
            ),
        )

        featured_response = self.client.get(
            reverse('shop'),
            {'featured': '1'},
        )
        catalog_products = list(featured_response.context['catalog_items'])

        self.assertTrue(featured_response.context['show_featured'])
        self.assertEqual(catalog_products, featured)
        self.assertContains(featured_response, 'Featured 1')
        self.assertNotContains(featured_response, 'View More')

    def test_shop_pagination_includes_last_page_number_when_not_adjacent(self):
        for index in range(13):
            self.create_product(
                'Product {}'.format(index + 1),
                Products.Category.FRUITS,
                '2.00',
            )

        response = self.client.get(reverse('shop'), {'page': '1'})

        self.assertContains(response, 'name="page" value="3"')
        self.assertContains(response, 'aria-label="Go to last page, page 3"')
        self.assertContains(response, '>Last</button>')


class DecreaseCartItemTests(TestCase):
    def test_removing_last_quantity_shows_add_to_cart_on_related_card(self):
        user = User.objects.create_user(username='decrease-customer', password='password')
        product = Products.objects.create(
            name='Apple',
            slug='apple',
            description='Fresh apple',
            image='products/images/apple.jpg',
            price_per_kg='2.50',
            stock_quantity=10,
        )
        related_product = Products.objects.create(
            name='Pear',
            slug='pear',
            description='Fresh pear',
            image='products/images/pear.jpg',
            price_per_kg='3.00',
            stock_quantity=10,
        )
        CartItem.objects.create(user=user, product=related_product, quantity=1)
        self.client.force_login(user)

        response = self.client.post(
            reverse('decrease_cart_item', args=[related_product.id])
        )

        self.assertRedirects(response, reverse('showcart'))
        self.assertFalse(
            CartItem.objects.filter(user=user, product=related_product).exists()
        )
        response = self.client.get(
            reverse('shop_detail_product', args=[product.slug])
        )

        self.assertContains(response, 'Add to cart')
        self.assertNotContains(response, 'Added to cart')
        self.assertContains(
            response,
            'action="{}"'.format(
                reverse('add_product_to_cart', args=[related_product.id])
            ),
        )


class IncreaseCartItemTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='customer', password='password')
        self.product = Products.objects.create(
            name='Apple',
            slug='apple',
            description='Fresh apple',
            image='products/images/apple.jpg',
            price_per_kg='2.50',
            stock_quantity=10,
        )
        self.cart_item = CartItem.objects.create(
            user=self.user,
            product=self.product,
            quantity=1,
        )
        self.client.force_login(self.user)

    def test_plus_url_increases_cart_quantity(self):
        response = self.client.post(
            reverse('increase_cart_item', args=[self.product.id])
        )

        self.cart_item.refresh_from_db()
        self.assertEqual(self.cart_item.quantity, 2)
        self.assertRedirects(response, reverse('showcart'))

        self.client.get(response.url)
        self.cart_item.refresh_from_db()
        self.assertEqual(self.cart_item.quantity, 2)

    def test_get_request_cannot_increment_cart_quantity(self):
        response = self.client.get(
            reverse('increase_cart_item', args=[self.product.id])
        )

        self.assertEqual(response.status_code, 405)
        self.cart_item.refresh_from_db()
        self.assertEqual(self.cart_item.quantity, 1)

    def test_plus_url_does_not_increase_quantity_above_five(self):
        self.cart_item.quantity = 5
        self.cart_item.save(update_fields=['quantity'])

        response = self.client.post(
            reverse('increase_cart_item', args=[self.product.id]),
            follow=True,
        )

        self.cart_item.refresh_from_db()
        self.assertEqual(self.cart_item.quantity, 5)
        self.assertContains(
            response,
            'Maximum 5 items can be added to the cart for this product.',
        )
        self.assertContains(response, 'site-messages')


    def test_cart_displays_subtotal_and_total_amount(self):
        response = self.client.get(reverse('showcart'))

        self.assertContains(response, 'Rs. 2.50')
        self.assertContains(response, 'Rs. 5.50')
        self.assertNotContains(response, 'Shipping to Ukraine')
        self.assertContains(
            response,
            '<a href="{}">'.format(
                reverse('shop_detail_product', args=[self.product.slug])
            ),
        )

    def test_out_of_stock_cart_product_is_hidden_from_cart_and_checkout(self):
        self.product.stock_quantity = 0
        self.product.save(update_fields=['stock_quantity'])

        cart_response = self.client.get(reverse('showcart'))
        checkout_response = self.client.get(reverse('checkout'))

        self.assertNotContains(cart_response, self.product.name)
        self.assertNotContains(checkout_response, self.product.name)

    def test_cart_uses_listed_weight_price(self):
        self.product.price = Decimal('70.00')
        self.product.min_weight = Decimal('100.00')
        self.product.min_weight_unit = Products.WeightUnit.GRAMS
        self.product.save(
            update_fields=['price', 'min_weight', 'min_weight_unit']
        )

        response = self.client.get(reverse('showcart'))

        self.assertEqual(response.context['subtotal'], Decimal('70.00'))

    def test_shipping_is_free_only_when_subtotal_exceeds_300(self):
        self.product.price = Decimal('300.00')
        self.product.save(update_fields=['price'])
        response = self.client.get(reverse('showcart'))

        self.assertEqual(response.context['shipping_cost'], Decimal('3.00'))
        self.assertEqual(response.context['total_amount'], Decimal('303.00'))
        self.assertContains(response, 'Flat rate: Rs. 3.00')

        self.product.price = Decimal('300.01')
        self.product.save(update_fields=['price'])
        response = self.client.get(reverse('showcart'))

        self.assertTrue(response.context['free_shipping'])
        self.assertEqual(response.context['shipping_cost'], Decimal('0.00'))
        self.assertEqual(response.context['total_amount'], Decimal('300.01'))
        self.assertContains(response, '<p class="mb-0">Free</p>', html=True)
        self.assertNotContains(response, 'Flat rate:')

        checkout_response = self.client.get(reverse('checkout'))
        self.assertEqual(checkout_response.context['shipping_cost'], Decimal('0.00'))
        self.assertEqual(checkout_response.context['total_amount'], Decimal('300.01'))

    def test_empty_cart_shows_centered_empty_state_with_site_navigation(self):
        CartItem.objects.filter(user=self.user).delete()

        response = self.client.get(reverse('showcart'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Your cart is empty')
        self.assertContains(response, 'Continue shopping')
        self.assertContains(response, reverse('shop'))
        self.assertContains(response, 'id="navbarCollapse"')
        self.assertNotContains(response, 'Proceed Checkout')
        self.assertNotContains(response, 'Coupon Code')
        self.assertContains(
            response,
            'class="container-fluid bg-dark text-white-50 footer pt-5"',
        )

    def test_checkout_button_links_to_checkout_view(self):
        response = self.client.get(reverse('showcart'))

        self.assertContains(response, 'href="{}"'.format(reverse('checkout')))
        self.assertContains(response, 'id="checkout-button"')

    def test_checkout_uses_shared_footer_spacing(self):
        response = self.client.get(reverse('checkout'))

        self.assertContains(
            response,
            'class="container-fluid bg-dark text-white-50 footer pt-5"',
        )

    def test_checkout_displays_cart_items_and_totals(self):
        response = self.client.get(reverse('checkout'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Apple')
        self.assertContains(response, 'Rs. 2.50')
        self.assertContains(response, 'Rs. 3.00')
        self.assertContains(response, 'Rs. 5.50')
        self.assertEqual(response.context['count_cart'], 1)
        self.assertEqual(response.context['subtotal'], Decimal('2.50'))
        self.assertEqual(response.context['shipping_cost'], Decimal('3.00'))
        self.assertEqual(response.context['total_amount'], Decimal('5.50'))
        self.assertContains(response, 'id="navbarCollapse"')
        self.assertContains(response, 'checkout-billing-fields d-flex flex-column')
        self.assertContains(response, 'checkout-order-notes mt-auto')
        self.assertContains(
            response,
            'class="container-fluid bg-dark text-white-50 footer pt-5"',
        )
        self.assertContains(response, 'href="/static/css/style.css?v=13"')
        self.assertContains(response, 'src="/static/js/main.js?v=2"')
        self.assertContains(response, 'src="/static/img/payment.png"')
        self.assertContains(response, 'class="container-fluid page-content-bg py-5"')

    def test_checkout_prefills_saved_customer_details(self):
        Customer.objects.create(
            user=self.user,
            first_name='Taylor',
            last_name='Customer',
            address='42 Market Street',
            town_city='Bengaluru',
            state='KA',
            pincode='560001',
            mobile='9876543210',
            email='taylor@example.com',
        )

        response = self.client.get(reverse('checkout'))

        self.assertEqual(response.context['form']['first_name'].value(), 'Taylor')
        self.assertContains(response, 'value="Taylor"')
        self.assertContains(response, 'value="taylor@example.com"')
        self.assertContains(response, 'id="checkout-state-toggle"')
        self.assertContains(response, 'profile-state-option checkout-state-option')
        self.assertContains(response, 'profile-state-option checkout-state-option active')
        self.assertContains(response, 'value="KA" checked required')

    def test_both_payment_methods_require_a_valid_checkout_form(self):
        for payment_method in (Payment.Method.CASH_ON_DELIVERY, Payment.Method.ONLINE):
            with self.subTest(payment_method=payment_method):
                response = self.client.post(
                    reverse('checkout'),
                    {'payment_method': payment_method, 'first_name': 'Taylor'},
                )

                self.assertEqual(response.status_code, 200)
                self.assertContains(response, 'Please fill out the form correctly')
                self.assertContains(response, 'novalidate')
                self.assertContains(response, 'value="Taylor"')
                self.assertTrue(response.context['form'].errors)
                self.assertFalse(Payment.objects.filter(user=self.user).exists())
                self.assertTrue(CartItem.objects.filter(user=self.user).exists())

    @patch('ecommerce.views.razorpay.Client')
    def test_valid_online_checkout_creates_payment_order_after_form_submission(self, client_class):
        client_class.return_value.order.create.return_value = {
            'id': 'order_test',
            'status': 'created',
        }

        response = self.client.post(
            reverse('checkout'),
            {
                'payment_method': Payment.Method.ONLINE,
                'first_name': 'Taylor',
                'last_name': 'Customer',
                'address': '42 Market Street',
                'town_city': 'Bengaluru',
                'state': 'KA',
                'pincode': '560001',
                'mobile': '9876543210',
                'email': 'taylor@example.com',
                'order_notes': '',
            },
        )

        self.assertEqual(response.status_code, 200)
        client_class.return_value.order.create.assert_called_once()
        self.assertEqual(response.context['razorpay_order_id'], 'order_test')
        self.assertContains(response, 'Continue to Pay Online')
        payment = Payment.objects.get(user=self.user)
        self.assertEqual(payment.payment_method, Payment.Method.ONLINE)
        self.assertEqual(payment.razorpay_order_id, 'order_test')

    def test_checkout_requires_login(self):
        self.client.logout()

        response = self.client.get(reverse('checkout'))

        self.assertRedirects(
            response,
            '{}?next={}'.format(reverse('login'), reverse('checkout')),
        )

    def test_cart_plus_button_posts_to_increase_url(self):
        response = self.client.get(reverse('showcart'))

        self.assertContains(
            response,
            '<form method="post" action="{}">'.format(
                reverse('increase_cart_item', args=[self.product.id])
            ),
            html=False,
        )
        self.assertContains(
            response,
            '<p class="form-control form-control-sm text-center border-0 bg-transparent mb-0">1</p>',
            html=True,
        )
        self.assertNotContains(response, 'value="1"', html=False)

    def test_shop_add_to_cart_uses_post_and_redirects_after_adding(self):
        product = Products.objects.create(
            name='Pear',
            slug='pear',
            description='Fresh pear',
            image='products/images/pear.jpg',
            price_per_kg='3.00',
            stock_quantity=10,
        )
        response = self.client.get(reverse('shop'))

        self.assertContains(
            response,
            'method="post"',
            html=False,
        )
        self.assertContains(
            response,
            'action="{}"'.format(
                reverse('add_product_to_cart', args=[product.id])
            ),
            html=False,
        )
        self.assertContains(
            response,
            'class="add-to-cart-form"',
            html=False,
        )
        self.assertContains(
            response,
            'value="{}"'.format(reverse('shop')),
            html=False,
        )
        filter_close = response.content.decode().find('</form>', response.content.decode().find('id="fruitform"'))
        add_form = response.content.decode().find(
            'action="{}"'.format(reverse('add_product_to_cart', args=[product.id]))
        )
        self.assertGreater(filter_close, -1)
        self.assertGreater(add_form, filter_close)

        add_response = self.client.post(
            reverse('add_product_to_cart', args=[product.id]),
            {'return_url': reverse('shop')},
        )
        self.assertRedirects(add_response, reverse('shop'))
        self.assertEqual(
            CartItem.objects.get(user=self.user, product=product).quantity,
            1,
        )
        shop_response = self.client.get(reverse('shop'))
        self.assertContains(shop_response, 'Go to cart')
        self.assertEqual(
            CartItem.objects.get(user=self.user, product=product).quantity,
            1,
        )


class AddProductToCartTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='detail-customer', password='password')
        self.product = Products.objects.create(
            name='Apple',
            slug='apple',
            description='Fresh apple',
            image='products/images/apple.jpg',
            price_per_kg='2.50',
            stock_quantity=10,
        )
        self.url = reverse('add_product_to_cart', args=[self.product.id])
        self.detail_url = reverse('shop_detail_product', args=[self.product.slug])
        self.client.force_login(self.user)

    def test_post_adds_selected_quantity_and_returns_to_product_detail(self):
        response = self.client.post(self.url, {'quantity': '3'})

        self.assertRedirects(response, self.detail_url)
        self.assertEqual(
            CartItem.objects.get(user=self.user, product=self.product).quantity,
            3,
        )
        detail_response = self.client.get(self.detail_url, {'quantity': '3'})
        self.assertContains(detail_response, 'Added to cart')
        self.assertContains(
            detail_response,
            '<a href="{}"'.format(reverse('showcart')),
            html=False,
        )

    def test_post_increments_existing_cart_quantity_by_selected_amount(self):
        CartItem.objects.create(user=self.user, product=self.product, quantity=2)

        response = self.client.post(self.url, {'quantity': '3'})

        self.assertRedirects(response, self.detail_url)
        self.assertEqual(
            CartItem.objects.get(user=self.user, product=self.product).quantity,
            5,
        )

    def test_post_rejects_non_positive_or_non_integer_quantity(self):
        for quantity in ('0', '-1', 'invalid'):
            with self.subTest(quantity=quantity):
                response = self.client.post(self.url, {'quantity': quantity})

                self.assertEqual(response.status_code, 400)
                self.assertFalse(
                    CartItem.objects.filter(user=self.user, product=self.product).exists()
                )

    def test_post_rejects_quantity_above_five(self):
        response = self.client.post(self.url, {'quantity': '6'})

        self.assertEqual(response.status_code, 400)
        self.assertFalse(
            CartItem.objects.filter(user=self.user, product=self.product).exists()
        )

    def test_post_rejects_existing_cart_total_above_five(self):
        CartItem.objects.create(user=self.user, product=self.product, quantity=4)

        response = self.client.post(self.url, {'quantity': '2'}, follow=True)

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            'Maximum 5 items can be added to the cart for this product.',
        )
        self.assertEqual(
            CartItem.objects.get(user=self.user, product=self.product).quantity,
            4,
        )

    def test_post_ignores_external_return_url(self):
        response = self.client.post(
            self.url,
            {'quantity': '1', 'return_url': 'https://example.com'},
        )

        self.assertEqual(
            response['Location'],
            self.detail_url,
        )

    def test_add_product_requires_post_and_authentication(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)

        self.client.logout()
        response = self.client.post(self.url, {'quantity': '1'})

        self.assertRedirects(
            response,
            '{}?next={}'.format(reverse('login'), self.url),
        )


class RemoveCartItemTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='customer', password='password')
        self.other_user = User.objects.create_user(username='another-customer', password='password')
        self.product = Products.objects.create(
            name='Apple',
            slug='apple',
            description='Fresh apple',
            image='products/images/apple.jpg',
            price_per_kg='2.50',
            stock_quantity=10,
        )
        self.cart_item = CartItem.objects.create(
            user=self.user,
            product=self.product,
            quantity=1,
        )
        self.url = reverse('remove_cart_item', args=[self.cart_item.id])

    def test_post_removes_cart_item_and_redirects_to_cart(self):
        self.client.force_login(self.user)

        response = self.client.post(self.url)

        self.assertRedirects(response, reverse('showcart'))
        self.assertFalse(CartItem.objects.filter(id=self.cart_item.id).exists())

    def test_remove_cart_button_posts_to_remove_url(self):
        self.client.force_login(self.user)

        response = self.client.get(reverse('showcart'))

        self.assertContains(response, 'action="{}"'.format(self.url))
        self.assertContains(response, 'name="csrfmiddlewaretoken"')

    def test_remove_cart_item_does_not_delete_another_users_item(self):
        self.client.force_login(self.other_user)

        response = self.client.post(self.url)

        self.assertEqual(response.status_code, 404)
        self.assertTrue(CartItem.objects.filter(id=self.cart_item.id).exists())

    def test_remove_cart_item_rejects_get_requests(self):
        self.client.force_login(self.user)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 405)


class CashOnDeliveryTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='customer', password='password')
        self.product = Products.objects.create(
            name='Apple',
            slug='apple',
            description='Fresh apple',
            image='products/images/apple.jpg',
            price_per_kg='2.50',
            stock_quantity=10,
        )
        CartItem.objects.create(user=self.user, product=self.product, quantity=2)
        self.client.force_login(self.user)

    def test_orders_page_shows_cart_item_count_in_navbar(self):
        response = self.client.get(reverse('orders'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['count_cart'], 1)
        self.assertContains(
            response,
            'class="container-fluid bg-dark text-white-50 footer pt-5"',
        )
        self.assertContains(
            response,
            'style="top: -5px; left: 15px; height: 20px; min-width: 20px;">1</span>',
        )

    def test_cash_on_delivery_creates_orders_and_redirects_to_order_history(self):
        response = self.client.post(
            reverse('checkout'),
            {
                'payment_method': 'cod',
                'first_name': 'Test',
                'last_name': 'Customer',
                'address': '123 Main Street',
                'town_city': 'Bengaluru',
                'state': 'KA',
                'pincode': '560001',
                'mobile': '9876543210',
                'email': 'test@example.com',
                'order_notes': '',
            },
        )

        self.assertRedirects(response, reverse('orders'))
        payment = Payment.objects.get(user=self.user)
        self.assertEqual(payment.amount, 8.0)
        self.assertEqual(payment.payment_method, Payment.Method.CASH_ON_DELIVERY)
        self.assertEqual(payment.razorpay_payment_status, 'pending')
        self.assertFalse(payment.paid)
        order = OrderPlaced.objects.get(user=self.user)
        self.assertEqual(order.product, self.product)
        self.assertEqual(order.quantity, 2)
        self.assertEqual(order.payment, payment)
        self.assertFalse(CartItem.objects.filter(user=self.user).exists())
        self.assertTrue(response.wsgi_request.user.customer_set.exists())
        orders_response = self.client.get(response.url)
        self.assertEqual(orders_response.status_code, 200)
        self.assertContains(orders_response, 'Payment: Cash on delivery')

    def test_delivered_order_shows_theme_status_and_delivery_date(self):
        response = self.client.post(
            reverse('checkout'),
            {
                'payment_method': 'cod',
                'first_name': 'Test',
                'last_name': 'Customer',
                'address': '123 Main Street',
                'town_city': 'Bengaluru',
                'state': 'KA',
                'pincode': '560001',
                'mobile': '9876543210',
                'email': 'test@example.com',
                'order_notes': '',
            },
        )
        self.assertRedirects(response, reverse('orders'))

        order = OrderPlaced.objects.get(user=self.user)
        delivered_date = timezone.now() - timedelta(days=1)
        order.status = 'Delivered'
        order.delivered_date = delivered_date
        order.save()
        order.save()

        self.assertEqual(order.delivered_date, delivered_date)
        response = self.client.get(reverse('orders'))
        self.assertContains(response, 'id="navbarCollapse"')
        self.assertContains(response, 'order-delivered')
        self.assertContains(response, 'class="container-fluid page-content-bg py-5"')
        self.assertContains(
            response,
            '<a href="{}">'.format(
                reverse('shop_detail_product', args=[self.product.slug])
            ),
        )
        self.assertContains(response, 'Delivered {}'.format(delivered_date.strftime('%b %d, %Y')))
        self.assertContains(response, 'order-delivered-badge')


class WishlistTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='customer', password='password')
        self.product = Products.objects.create(
            name='Apple',
            slug='apple',
            description='Fresh apple',
            image='products/images/apple.jpg',
            price_per_kg='2.50',
            stock_quantity=10,
        )

    def test_wishlist_product_image_links_to_product_detail(self):
        self.client.force_login(self.user)
        WishlistItem.objects.create(user=self.user, product=self.product)

        response = self.client.get(reverse('wishlist_page'))

        self.assertContains(
            response,
            '<a href="{}">'.format(
                reverse('shop_detail_product', args=[self.product.slug])
            ),
        )

    def test_wishlist_hides_products_without_stock(self):
        self.client.force_login(self.user)
        WishlistItem.objects.create(user=self.user, product=self.product)
        self.product.stock_quantity = 0
        self.product.save(update_fields=['stock_quantity'])

        response = self.client.get(reverse('wishlist_page'))

        self.assertNotContains(response, self.product.name)

    def test_wishlist_uses_shared_footer_spacing(self):
        self.client.force_login(self.user)

        response = self.client.get(reverse('wishlist_page'))

        self.assertContains(
            response,
            'class="container-fluid bg-dark text-white-50 footer pt-5"',
        )

    def test_post_adds_product_to_wishlist(self):
        self.client.force_login(self.user)

        response = self.client.post(
            reverse('wish_list'),
            {'prod_id': self.product.id},
        )

        self.assertEqual(response.status_code, 200)
        self.assertJSONEqual(response.content, {'status': 'added'})
        self.assertTrue(
            WishlistItem.objects.filter(user=self.user, product=self.product).exists()
        )

    def test_second_post_removes_product_from_wishlist(self):
        self.client.force_login(self.user)
        url = reverse('wish_list')

        self.client.post(url, {'prod_id': self.product.id})
        response = self.client.post(url, {'prod_id': self.product.id})

        self.assertJSONEqual(response.content, {'status': 'removed'})
        self.assertEqual(
            WishlistItem.objects.filter(user=self.user, product=self.product).count(),
            0,
        )

    def test_wishlist_requires_login(self):
        response = self.client.post(reverse('wish_list'), {'prod_id': self.product.id})

        self.assertEqual(response.status_code, 401)
        self.assertJSONEqual(
            response.content,
            {'error': 'Please log in to update your wishlist.'},
        )

    def test_wishlist_rejects_get_requests(self):
        response = self.client.get(reverse('wish_list'), {'prod_id': self.product.id})

        self.assertEqual(response.status_code, 405)

    def test_wishlist_requires_a_product_id(self):
        self.client.force_login(self.user)

        response = self.client.post(reverse('wish_list'))

        self.assertEqual(response.status_code, 400)

    def test_shop_wishlist_button_uses_the_django_url(self):
        self.client.force_login(self.user)

        response = self.client.get(reverse('shop'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-wishlist-url="/ecommerce/wishlist"')
        self.assertContains(response, 'data-product-id="{}'.format(self.product.id))
        self.assertContains(response, 'aria-pressed="false"')
        self.assertContains(response, '<span class="wishlist-label">Wishlist</span>', html=False)

    def test_shop_shows_wishlisted_label_for_wishlisted_product(self):
        self.client.force_login(self.user)
        WishlistItem.objects.create(user=self.user, product=self.product)

        response = self.client.get(reverse('shop'))

        self.assertContains(response, 'aria-pressed="true"')
        self.assertContains(response, '<span class="wishlist-label">Wishlisted</span>', html=False)

