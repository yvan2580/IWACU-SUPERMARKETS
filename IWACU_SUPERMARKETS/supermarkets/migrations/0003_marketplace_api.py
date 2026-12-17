import django.db.models.deletion
import uuid
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('supermarkets', '0002_department_employee_employeebranchassignment_and_more'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name='supermarket', name='category',
            field=models.CharField(default='General merchandise', max_length=100),
        ),
        migrations.AddField(
            model_name='supermarket', name='opening_hours',
            field=models.CharField(blank=True, max_length=180),
        ),
        migrations.AddField(
            model_name='supermarket', name='listing_management',
            field=models.CharField(
                choices=[('business', 'Managed by business'), ('iwacu', 'Managed by Iwacu')],
                default='business', max_length=20,
            ),
        ),
        migrations.AddField(
            model_name='branch', name='opening_hours',
            field=models.CharField(blank=True, max_length=180),
        ),
        migrations.CreateModel(
            name='Product',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('name', models.CharField(max_length=180)),
                ('slug', models.SlugField(max_length=180)),
                ('category', models.CharField(max_length=100)),
                ('description', models.TextField(blank=True)),
                ('unit_label', models.CharField(blank=True, max_length=100)),
                ('price', models.DecimalField(decimal_places=2, max_digits=12)),
                ('stock_quantity', models.PositiveIntegerField(default=0)),
                ('image_url', models.URLField(blank=True)),
                ('is_published', models.BooleanField(default=False)),
                ('branch', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='products', to='supermarkets.branch')),
                ('supermarket', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='products', to='supermarkets.supermarket')),
            ],
            options={
                'ordering': ['name'],
                'constraints': [models.UniqueConstraint(fields=('supermarket', 'slug'), name='unique_product_slug_per_business')],
            },
        ),
        migrations.CreateModel(
            name='Order',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('reference', models.CharField(max_length=24, unique=True)),
                ('customer_name', models.CharField(max_length=180)),
                ('customer_email', models.EmailField(blank=True, max_length=254)),
                ('customer_phone', models.CharField(max_length=20)),
                ('delivery_address', models.CharField(blank=True, max_length=255)),
                ('payment_method', models.CharField(choices=[('mobile_money', 'Mobile Money'), ('bank_card', 'Bank card'), ('cash_on_delivery', 'Cash on delivery')], max_length=24)),
                ('payment_status', models.CharField(default='unpaid', max_length=20)),
                ('status', models.CharField(choices=[('received', 'Received'), ('accepted', 'Accepted'), ('cancelled', 'Cancelled')], default='received', max_length=20)),
                ('total', models.DecimalField(decimal_places=2, max_digits=12)),
                ('customer', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='marketplace_orders', to=settings.AUTH_USER_MODEL)),
            ],
            options={'ordering': ['-created_at']},
        ),
        migrations.CreateModel(
            name='OrderItem',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('product_name', models.CharField(max_length=180)),
                ('unit_price', models.DecimalField(decimal_places=2, max_digits=12)),
                ('quantity', models.PositiveIntegerField()),
                ('order', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='items', to='supermarkets.order')),
                ('product', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='order_items', to='supermarkets.product')),
                ('supermarket', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='order_items', to='supermarkets.supermarket')),
            ],
            options={'ordering': ['created_at']},
        ),
        migrations.CreateModel(
            name='ProductRequest',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('reference', models.CharField(max_length=24, unique=True)),
                ('product_name', models.CharField(max_length=180)),
                ('category', models.CharField(max_length=100)),
                ('quantity', models.CharField(max_length=80)),
                ('fulfillment', models.CharField(choices=[('delivery', 'Delivery'), ('pickup', 'Store pickup')], max_length=20)),
                ('preferred_window', models.CharField(blank=True, max_length=80)),
                ('fulfillment_note', models.CharField(max_length=255)),
                ('status', models.CharField(choices=[('received', 'Received'), ('reviewing', 'Reviewing'), ('fulfilled', 'Fulfilled'), ('closed', 'Closed')], default='received', max_length=24)),
                ('customer', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='product_requests', to=settings.AUTH_USER_MODEL)),
            ],
            options={'ordering': ['-created_at']},
        ),
    ]
