from django.core.management.base import BaseCommand
from django.db import transaction
from catalog.models import UnitOfMeasure, ProductCategory, TaxCategory

UNITS = [
    ("Piece", "pc", "count", 0),
    ("Pack", "pack", "count", 0),
    ("Kilogram", "kg", "mass", 3),
    ("Gram", "g", "mass", 0),
    ("Litre", "L", "volume", 3),
    ("Millilitre", "ml", "volume", 0),
    ("Metre", "m", "length", 3),
]
CATEGORIES = ["Food & Groceries", "Beverages", "Household", "Personal Care", "Health & Beauty", "Baby Products", "Electronics", "Clothing", "Stationery", "Other"]


class Command(BaseCommand):
    help = "Create neutral starter units, categories and a generic tax category (no tax rate is assumed)."

    @transaction.atomic
    def handle(self, *args, **options):
        for name, abbreviation, measurement_type, decimals in UNITS:
            UnitOfMeasure.objects.get_or_create(
                abbreviation=abbreviation,
                defaults={"name": name, "measurement_type": measurement_type, "decimal_places": decimals},
            )
        for index, name in enumerate(CATEGORIES):
            from django.utils.text import slugify
            slug = slugify(name)
            ProductCategory.objects.get_or_create(slug=slug, defaults={"name": name, "display_order": index})
        TaxCategory.objects.get_or_create(code="unclassified", defaults={"name": "Unclassified", "description": "Assign the applicable tax treatment after confirming current tax requirements."})
        self.stdout.write(self.style.SUCCESS("Reference data initialized. No tax rate has been assumed."))
