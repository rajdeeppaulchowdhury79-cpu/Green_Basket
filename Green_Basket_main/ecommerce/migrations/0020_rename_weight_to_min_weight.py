from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('ecommerce', '0019_product_weight_pricing'),
    ]

    operations = [
        migrations.RenameField(
            model_name='products',
            old_name='weight',
            new_name='min_weight',
        ),
        migrations.RenameField(
            model_name='products',
            old_name='weight_unit',
            new_name='min_weight_unit',
        ),
    ]
