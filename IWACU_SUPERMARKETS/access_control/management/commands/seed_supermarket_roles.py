from django.core.management.base import BaseCommand
from django.db import transaction
from supermarkets.models import Supermarket
from platform_ops.services import ensure_default_supermarket_roles


class Command(BaseCommand):
    help = "Create/update standard roles for all existing supermarkets."

    @transaction.atomic
    def handle(self, *args, **options):
        count = 0
        for supermarket in Supermarket.objects.all():
            ensure_default_supermarket_roles(supermarket)
            count += 1
        self.stdout.write(self.style.SUCCESS(f"Initialized standard roles for {count} supermarkets."))
