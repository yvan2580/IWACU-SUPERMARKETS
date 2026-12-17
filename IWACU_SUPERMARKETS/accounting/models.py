from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from supermarkets.models import BaseModel, Supermarket


class AccountingEntity(BaseModel):
    class EntityType(models.TextChoices):
        PLATFORM = "platform", "IWACU platform"
        SUPERMARKET = "supermarket", "Supermarket"

    supermarket = models.OneToOneField(Supermarket, on_delete=models.PROTECT, null=True, blank=True, related_name="accounting_entity")
    entity_type = models.CharField(max_length=16, choices=EntityType.choices)
    entity_code = models.CharField(max_length=40, unique=True)
    name = models.CharField(max_length=180)
    currency = models.CharField(max_length=3, default="RWF")
    is_active = models.BooleanField(default=True)

    def clean(self):
        super().clean()
        if self.entity_type == self.EntityType.PLATFORM and self.supermarket_id:
            raise ValidationError("Platform accounting entity cannot be linked to a supermarket.")
        if self.entity_type == self.EntityType.SUPERMARKET and not self.supermarket_id:
            raise ValidationError("Supermarket accounting entity requires a supermarket.")


class ChartOfAccount(BaseModel):
    class AccountType(models.TextChoices):
        ASSET = "asset", "Asset"
        LIABILITY = "liability", "Liability"
        EQUITY = "equity", "Equity"
        REVENUE = "revenue", "Revenue"
        EXPENSE = "expense", "Expense"

    entity = models.ForeignKey(AccountingEntity, on_delete=models.PROTECT, related_name="accounts")
    parent = models.ForeignKey("self", on_delete=models.PROTECT, null=True, blank=True, related_name="children")
    account_code = models.CharField(max_length=40)
    account_name = models.CharField(max_length=160)
    account_type = models.CharField(max_length=12, choices=AccountType.choices)
    is_control_account = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["entity", "account_code"], name="unique_account_code_per_entity")]
        ordering = ["account_code"]


class AccountingPeriod(BaseModel):
    entity = models.ForeignKey(AccountingEntity, on_delete=models.PROTECT, related_name="periods")
    name = models.CharField(max_length=80)
    start_date = models.DateField()
    end_date = models.DateField()
    is_closed = models.BooleanField(default=False)

    def clean(self):
        super().clean()
        if self.end_date < self.start_date:
            raise ValidationError("Accounting period end cannot precede its start.")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["entity", "name"], name="unique_accounting_period_name")]


class JournalEntry(BaseModel):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        POSTED = "posted", "Posted"
        REVERSED = "reversed", "Reversed"

    entity = models.ForeignKey(AccountingEntity, on_delete=models.PROTECT, related_name="journal_entries")
    period = models.ForeignKey(AccountingPeriod, on_delete=models.PROTECT, related_name="journal_entries")
    entry_number = models.CharField(max_length=60)
    entry_date = models.DateField()
    description = models.TextField()
    source_type = models.CharField(max_length=80, blank=True)
    source_id = models.CharField(max_length=100, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    posted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    posted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["entity", "entry_number"], name="unique_journal_number_per_entity")]
        indexes = [models.Index(fields=["entity", "entry_date", "status"])]

    def save(self, *args, **kwargs):
        if self.pk and JournalEntry.objects.filter(pk=self.pk, status=self.Status.POSTED).exists():
            raise ValidationError("Posted journal entries are immutable; create a reversal or adjustment.")
        return super().save(*args, **kwargs)


class JournalLine(BaseModel):
    entry = models.ForeignKey(JournalEntry, on_delete=models.PROTECT, related_name="lines")
    account = models.ForeignKey(ChartOfAccount, on_delete=models.PROTECT, related_name="journal_lines")
    description = models.CharField(max_length=255, blank=True)
    debit_amount = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    credit_amount = models.DecimalField(max_digits=16, decimal_places=2, default=0)

    def clean(self):
        super().clean()
        if self.debit_amount < 0 or self.credit_amount < 0:
            raise ValidationError("Debit and credit cannot be negative.")
        if (self.debit_amount > 0) == (self.credit_amount > 0):
            raise ValidationError("A journal line must have either a debit or a credit, not both.")
        if self.entry_id and self.account_id and self.entry.entity_id != self.account.entity_id:
            raise ValidationError("Journal account must belong to the same accounting entity.")


class FinancialAccount(BaseModel):
    class AccountType(models.TextChoices):
        CASH = "cash", "Cash"
        BANK = "bank", "Bank"
        MOBILE_MONEY = "mobile_money", "Mobile money"
        OTHER = "other", "Other"

    entity = models.ForeignKey(AccountingEntity, on_delete=models.PROTECT, related_name="financial_accounts")
    name = models.CharField(max_length=120)
    account_type = models.CharField(max_length=16, choices=AccountType.choices)
    account_reference = models.CharField(max_length=120, blank=True)
    currency = models.CharField(max_length=3, default="RWF")
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["entity", "name"], name="unique_financial_account_name")]


class ExpenseCategory(BaseModel):
    entity = models.ForeignKey(AccountingEntity, on_delete=models.CASCADE, related_name="expense_categories")
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["entity", "name"], name="unique_expense_category_per_entity")]


class Expense(BaseModel):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        APPROVED = "approved", "Approved"
        PAID = "paid", "Paid"
        REJECTED = "rejected", "Rejected"

    entity = models.ForeignKey(AccountingEntity, on_delete=models.PROTECT, related_name="expenses")
    category = models.ForeignKey(ExpenseCategory, on_delete=models.PROTECT, related_name="expenses")
    financial_account = models.ForeignKey(FinancialAccount, on_delete=models.PROTECT, null=True, blank=True, related_name="expenses")
    expense_number = models.CharField(max_length=60)
    expense_date = models.DateField()
    amount = models.DecimalField(max_digits=16, decimal_places=2)
    currency = models.CharField(max_length=3, default="RWF")
    description = models.TextField()
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="expenses_approved")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["entity", "expense_number"], name="unique_expense_number_per_entity")]


class SalesInvoice(BaseModel):
    order = models.OneToOneField("marketplace.Order", on_delete=models.PROTECT, related_name="invoice")
    invoice_number = models.CharField(max_length=60, unique=True)
    issue_date = models.DateField()
    due_date = models.DateField(null=True, blank=True)
    total_amount = models.DecimalField(max_digits=16, decimal_places=2)
    status = models.CharField(max_length=16, default="issued")


class FinancialTransaction(BaseModel):
    financial_account = models.ForeignKey(FinancialAccount, on_delete=models.PROTECT, related_name="transactions")
    transaction_type = models.CharField(max_length=30)
    amount = models.DecimalField(max_digits=16, decimal_places=2)
    reference = models.CharField(max_length=120, blank=True)
    transaction_date = models.DateTimeField()
    description = models.CharField(max_length=255, blank=True)
    source_type = models.CharField(max_length=80, blank=True)
    source_id = models.CharField(max_length=100, blank=True)


class BankReconciliation(BaseModel):
    financial_account = models.ForeignKey(FinancialAccount, on_delete=models.PROTECT, related_name="reconciliations")
    period_start = models.DateField()
    period_end = models.DateField()
    statement_balance = models.DecimalField(max_digits=16, decimal_places=2)
    status = models.CharField(max_length=16, default="draft")
    completed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)


class BankReconciliationItem(BaseModel):
    reconciliation = models.ForeignKey(BankReconciliation, on_delete=models.CASCADE, related_name="items")
    transaction = models.ForeignKey(FinancialTransaction, on_delete=models.PROTECT, null=True, blank=True)
    statement_reference = models.CharField(max_length=120, blank=True)
    amount = models.DecimalField(max_digits=16, decimal_places=2)
    is_matched = models.BooleanField(default=False)
