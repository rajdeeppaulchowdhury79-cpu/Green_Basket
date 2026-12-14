from decimal import Decimal, ROUND_HALF_UP

from django.db import migrations, models


def populate_weight_prices(apps, schema_editor):
    Products = apps.get_model('ecommerce', 'Products')
    database = schema_editor.connection.alias

    for product in Products.objects.using(database).only(
        'pk',
        'price_per_kg',
        'original_price_per_kg',
        'weight',
        'weight_unit',
    ).iterator():
        weight = product.weight
        if weight is None or weight <= 0:
            weight_in_kg = Decimal('1')
        elif product.weight_unit == 'gm':
            weight_in_kg = weight / Decimal('1000')
        else:
            weight_in_kg = weight

        product.price = (
            product.price_per_kg * weight_in_kg
        ).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        if product.original_price_per_kg is not None:
            product.original_price = (
                product.original_price_per_kg * weight_in_kg
            ).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        product.save(
            using=database,
            update_fields=['price', 'original_price'],
        )


class Migration(migrations.Migration):

    dependencies = [
        ('ecommerce', '0018_alter_productreview_comment'),
    ]

    operations = [
        migrations.AddField(
            model_name='products',
            name='price',
            field=models.DecimalField(
                decimal_places=2,
                max_digits=8,
                null=True,
            ),
        ),
        migrations.AddField(
            model_name='products',
            name='original_price',
            field=models.DecimalField(
                blank=True,
                decimal_places=2,
                max_digits=8,
                null=True,
            ),
        ),
        migrations.RunPython(populate_weight_prices, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='products',
            name='price',
            field=models.DecimalField(decimal_places=2, max_digits=8),
        ),
        migrations.AlterField(
            model_name='products',
            name='price_per_kg',
            field=models.DecimalField(
                decimal_places=2,
                editable=False,
                max_digits=10,
            ),
        ),
        migrations.AlterField(
            model_name='products',
            name='original_price_per_kg',
            field=models.DecimalField(
                blank=True,
                decimal_places=2,
                editable=False,
                max_digits=10,
                null=True,
            ),
        ),
        migrations.RemoveField(
            model_name='products',
            name='min_weight',
        ),
        migrations.RemoveField(
            model_name='products',
            name='min_weight_unit',
        ),
    ]
