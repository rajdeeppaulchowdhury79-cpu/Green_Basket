from decimal import Decimal, ROUND_HALF_UP

from django.db import models
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.utils import timezone


def validate_testimonial_word_count(value):
    if len(value.split()) > 70:
        raise ValidationError("Comments may not exceed 70 words.")


class Products(models.Model):
    class Rating(models.IntegerChoices):
            ONE = 1, '1 star'
            TWO = 2, '2 stars'
            THREE = 3, '3 stars'
            FOUR = 4, '4 stars'
            FIVE = 5, '5 stars'
    class Category(models.TextChoices):
        FRUITS = "fruits", "Fruits"
        VEGETABLES = "vegetables", "Vegetables"
        

    class WeightUnit(models.TextChoices):
        GRAMS = "gm", "gm"
        KILOGRAMS = "kg", "kg"

    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=120, unique=True)
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.FRUITS)
    description = models.TextField()
    image = models.ImageField(upload_to='products/images')
    price = models.DecimalField(max_digits=8, decimal_places=2)
    original_price = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    price_per_kg = models.DecimalField(max_digits=10, decimal_places=2, editable=False)
    original_price_per_kg = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        editable=False,
    )
    rating = models.PositiveSmallIntegerField(
        choices=Rating.choices,
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(5)],
    )
    min_weight = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    min_weight_unit = models.CharField(
        max_length=2,
        choices=WeightUnit.choices,
        default=WeightUnit.GRAMS,
    )
    country_of_origin = models.CharField(max_length=100, blank=True, default='')
    quality = models.CharField(max_length=100, blank=True, default='')
    quality_check = models.CharField(max_length=100, blank=True, default='')
    stock_quantity = models.PositiveIntegerField(default=0)
    is_available = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_featured = models.BooleanField(default=False)
    class Meta:
        ordering = ["name"]
        verbose_name = "Product"
        verbose_name_plural = "Products"

    def _weight_in_kilograms(self):
        if self.min_weight is None:
            return Decimal('1')
        weight = Decimal(str(self.min_weight))
        if weight <= 0:
            return Decimal('1')
        if self.min_weight_unit == self.WeightUnit.GRAMS:
            return weight / Decimal('1000')
        return weight

    def _price_for_weight(self, price_per_kg):
        if price_per_kg is None:
            return None
        return (
            Decimal(str(price_per_kg)) * self._weight_in_kilograms()
        ).quantize(
            Decimal('0.01'),
            rounding=ROUND_HALF_UP,
        )

    def _price_per_kilogram(self, price):
        if price is None:
            return None
        return (Decimal(str(price)) / self._weight_in_kilograms()).quantize(
            Decimal('0.01'),
            rounding=ROUND_HALF_UP,
        )

    def save(self, *args, **kwargs):
        if self._state.adding and self.price is None:
            self.price = self._price_for_weight(self.price_per_kg)
        if (
            self._state.adding
            and self.original_price is None
            and self.original_price_per_kg is not None
        ):
            self.original_price = self._price_for_weight(
                self.original_price_per_kg
            )

        self.price_per_kg = self._price_per_kilogram(self.price)
        self.original_price_per_kg = self._price_per_kilogram(
            self.original_price
        )

        if 'update_fields' in kwargs:
            update_fields = set(kwargs['update_fields'])
            if update_fields.intersection(
                {'price', 'min_weight', 'min_weight_unit'}
            ):
                update_fields.add('price_per_kg')
            if update_fields.intersection(
                {'original_price', 'min_weight', 'min_weight_unit'}
            ):
                update_fields.add('original_price_per_kg')
            kwargs['update_fields'] = update_fields

        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class ProductReview(models.Model):
    class Rating(models.IntegerChoices):
        ONE = 1, '1 star'
        TWO = 2, '2 stars'
        THREE = 3, '3 stars'
        FOUR = 4, '4 stars'
        FIVE = 5, '5 stars'

    product = models.ForeignKey(Products, on_delete=models.CASCADE, related_name='reviews')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='product_reviews')
    rating = models.PositiveSmallIntegerField(
        choices=Rating.choices,
        validators=[MinValueValidator(1), MaxValueValidator(5)],
    )
    comment = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-rating']
        constraints = [
            models.UniqueConstraint(
                fields=['product', 'user'],
                name='unique_product_review_per_user',
            ),
        ]

    def __str__(self):
        return '{} review for {}'.format(self.user, self.product)


class Testimonial(models.Model):
    name = models.CharField(max_length=100)
    profession = models.CharField(max_length=100)
    rating = models.PositiveSmallIntegerField(
        choices=ProductReview.Rating.choices,
        validators=[MinValueValidator(1), MaxValueValidator(5)],
    )
    comment = models.TextField(validators=[validate_testimonial_word_count])
    image = models.ImageField(upload_to='testimonials/images/')

    class Meta:
        ordering = ['id']

    def __str__(self):
        return '{} ({} stars)'.format(self.name, self.rating)


class CartItem(models.Model):
    product = models.ForeignKey(Products, on_delete=models.CASCADE)
    quantity = models.PositiveIntegerField(
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(10)],
    )
    user = models.ForeignKey(User, on_delete=models.CASCADE)

    def __str__(self):
        return f"{self.quantity} of {self.product.name}"


class WishlistItem(models.Model):
    product = models.ForeignKey(Products, on_delete=models.CASCADE)
    user = models.ForeignKey(User, on_delete=models.CASCADE)

    # class Meta:
    #     constraints = [
    #         models.UniqueConstraint(
    #             fields=["user", "product"],
    #             name="unique_wishlist_item_per_user",
    #         ),
    #     ]

    def __str__(self):
        return f"{self.user} wishes for {self.product.name}"


class Customer(models.Model):
    INDIA_STATES_AND_TERRITORIES = [
        ("AN", "Andaman and Nicobar Islands"),
        ("AP", "Andhra Pradesh"),
        ("AR", "Arunachal Pradesh"),
        ("AS", "Assam"),
        ("BR", "Bihar"),
        ("CH", "Chandigarh"),
        ("CT", "Chhattisgarh"),
        ("DN", "Dadra and Nagar Haveli and Daman and Diu"),
        ("DL", "Delhi"),
        ("GA", "Goa"),
        ("GJ", "Gujarat"),
        ("HR", "Haryana"),
        ("HP", "Himachal Pradesh"),
        ("JK", "Jammu and Kashmir"),
        ("JH", "Jharkhand"),
        ("KA", "Karnataka"),
        ("KL", "Kerala"),
        ("LA", "Ladakh"),
        ("LD", "Lakshadweep"),
        ("MP", "Madhya Pradesh"),
        ("MH", "Maharashtra"),
        ("MN", "Manipur"),
        ("ML", "Meghalaya"),
        ("MZ", "Mizoram"),
        ("NL", "Nagaland"),
        ("OD", "Odisha"),
        ("PY", "Puducherry"),
        ("PB", "Punjab"),
        ("RJ", "Rajasthan"),
        ("SK", "Sikkim"),
        ("TN", "Tamil Nadu"),
        ("TG", "Telangana"),
        ("TR", "Tripura"),
        ("UP", "Uttar Pradesh"),
        ("UT", "Uttarakhand"),
        ("WB", "West Bengal"),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True)
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    address = models.CharField(max_length=255)
    town_city = models.CharField(max_length=100)
    state = models.CharField(max_length=2, choices=INDIA_STATES_AND_TERRITORIES, null=True)
    pincode = models.CharField(
        max_length=6,
        validators=[RegexValidator(r"\A[0-9]{6}\Z", "Enter a 6-digit pincode.")],
    )
    mobile = models.CharField(
        max_length=10,
        validators=[RegexValidator(r"\A[0-9]{10}\Z", "Enter a 10-digit mobile number.")],
    )
    email = models.EmailField()
    profile_image = models.ImageField(
        upload_to="customers/profile/",
        blank=True,
    )
    order_notes = models.TextField(blank=True, null=True)

    def __str__(self):
        return f"{self.first_name} {self.last_name}"


STATUS_CHOICES = (
        ('Accepted', 'Accepted'),
        ('Packed', 'Packed'),
        ('On The Way', 'On The Way'),
        ('Delivered', 'Delivered'),
        ('Cancel', 'Cancel'),
        ('Pending', 'Pending'),
    )


class Payment(models.Model):
    class Method(models.TextChoices):
        ONLINE = "online", "Online"
        CASH_ON_DELIVERY = "cod", "Cash on delivery"

    user = models.ForeignKey(User, on_delete=models.CASCADE)
    amount = models.FloatField()
    payment_method = models.CharField(
        max_length=20,
        choices=Method.choices,
        default=Method.ONLINE,
    )
    razorpay_order_id = models.CharField(max_length=100, blank=True, null=True)
    razorpay_payment_status = models.CharField(max_length=100, blank=True, null=True)
    razorpay_payment_id = models.CharField(max_length=100, blank=True, null=True)
    paid = models.BooleanField(default=False)

    def __str__(self):
        return "{} payment for {} ({:.2f})".format(
            self.get_payment_method_display(),
            self.user,
            self.amount,
        )


class OrderPlaced(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    # customer = models.ForeignKey(Customer, on_delete=models.CASCADE)
    product = models.ForeignKey(Products, on_delete=models.CASCADE)
    quantity = models.PositiveIntegerField(
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(10)],
    )
    ordered_date = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=50, choices=STATUS_CHOICES, default='Pending')
    payment = models.ForeignKey(Payment, on_delete=models.CASCADE, default="")
    delivered_date = models.DateTimeField(null=True, blank=True)


    @property
    def total_cost(self):
        return self.quantity * self.product.price

    def __str__(self):
        return "Order #{}: {} x{} for {}".format(
            self.pk or "new",
            self.product,
            self.quantity,
            self.user,
        )

    def clean(self):
        if self.pk:
            previous = OrderPlaced.objects.filter(pk=self.pk).first()
            if previous and previous.status == "Delivered" and self.status != "Delivered":
                raise ValidationError(
                    {"status": "Delivered orders cannot be changed to another status."}
                )
    def save(self, *args, **kwargs):
        if self.pk:
            previous = OrderPlaced.objects.filter(pk=self.pk).first()
            if previous and previous.status == "Delivered":
                self.status = "Delivered"
                self.delivered_date = previous.delivered_date or timezone.now()
            elif self.status == "Delivered" and not self.delivered_date:
                self.delivered_date = timezone.now()
        elif self.status == "Delivered" and not self.delivered_date:
            self.delivered_date = timezone.now()
        super().save(*args, **kwargs)
            