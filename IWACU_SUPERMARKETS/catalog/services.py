from decimal import Decimal
from django.core.exceptions import ValidationError
from django.db import transaction
from catalog.models import BranchListing, PriceHistory


@transaction.atomic
def change_listing_price(*, listing, new_price, changed_by=None, reason=""):
    listing = BranchListing.objects.select_for_update().get(pk=listing.pk)
    new_price = Decimal(str(new_price))
    if new_price < 0:
        raise ValidationError("Selling price cannot be negative.")
    old_price = listing.selling_price
    if old_price == new_price:
        return None
    listing.selling_price = new_price
    listing.full_clean()
    listing.save(update_fields=["selling_price", "updated_at"])
    return PriceHistory.objects.create(
        listing=listing, old_price=old_price, new_price=new_price,
        changed_by=changed_by, reason=reason,
    )
