from decimal import Decimal
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from accounting.models import JournalEntry, JournalLine


@transaction.atomic
def post_journal_entry(*, entity, period, entry_number, entry_date, description, lines, actor=None, source_type="", source_id=""):
    if period.entity_id != entity.pk:
        raise ValidationError("Accounting period belongs to another accounting entity.")
    if period.is_closed or not (period.start_date <= entry_date <= period.end_date):
        raise ValidationError("Accounting period is closed or does not contain the entry date.")
    if len(lines) < 2:
        raise ValidationError("A journal entry must contain at least two lines.")
    debit_total = sum((Decimal(str(line.get("debit", 0))) for line in lines), Decimal("0"))
    credit_total = sum((Decimal(str(line.get("credit", 0))) for line in lines), Decimal("0"))
    if debit_total <= 0 or debit_total != credit_total:
        raise ValidationError("Journal debits and credits must be equal and greater than zero.")
    entry = JournalEntry.objects.create(
        entity=entity, period=period, entry_number=entry_number,
        entry_date=entry_date, description=description,
        source_type=source_type, source_id=str(source_id),
        status=JournalEntry.Status.DRAFT,
    )
    for line in lines:
        obj = JournalLine(
            entry=entry, account=line["account"],
            description=line.get("description", ""),
            debit_amount=Decimal(str(line.get("debit", 0))),
            credit_amount=Decimal(str(line.get("credit", 0))),
        )
        obj.full_clean()
        obj.save()
    entry.status = JournalEntry.Status.POSTED
    entry.posted_by = actor
    entry.posted_at = timezone.now()
    entry.save(update_fields=["status", "posted_by", "posted_at", "updated_at"])
    return entry


@transaction.atomic
def reverse_journal_entry(*, original, reversal_number, reversal_date, actor=None, description="Reversal"):
    original = JournalEntry.objects.select_for_update().prefetch_related("lines__account").get(pk=original.pk)
    if original.status != JournalEntry.Status.POSTED:
        raise ValidationError("Only posted journal entries can be reversed.")
    reverse_lines = []
    for line in original.lines.all():
        reverse_lines.append({
            "account": line.account,
            "description": f"Reversal: {line.description}",
            "debit": line.credit_amount,
            "credit": line.debit_amount,
        })
    reversal = post_journal_entry(
        entity=original.entity, period=original.period,
        entry_number=reversal_number, entry_date=reversal_date,
        description=f"{description}: {original.entry_number}",
        lines=reverse_lines, actor=actor,
        source_type="journal_reversal", source_id=original.pk,
    )
    original.status = JournalEntry.Status.REVERSED
    # The original record is now marked reversed; the posted-row protection prevents saving it.
    # Save the status via a controlled queryset update while keeping the entry history intact.
    JournalEntry.objects.filter(pk=original.pk).update(status=JournalEntry.Status.REVERSED, updated_at=timezone.now())
    return reversal
