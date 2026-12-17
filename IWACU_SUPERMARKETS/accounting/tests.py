from decimal import Decimal
from datetime import date
from django.test import TestCase
from django.core.exceptions import ValidationError
from supermarkets.models import Supermarket
from accounting.models import AccountingEntity, AccountingPeriod, ChartOfAccount
from accounting.services import post_journal_entry


class AccountingTests(TestCase):
    def setUp(self):
        self.market = Supermarket.objects.create(business_name="Accounts Market", slug="accounts-market")
        self.entity = AccountingEntity.objects.create(supermarket=self.market, entity_type=AccountingEntity.EntityType.SUPERMARKET, entity_code="ACC-MKT", name="Accounts Market")
        self.period = AccountingPeriod.objects.create(entity=self.entity, name="FY-2026", start_date=date(2026, 1, 1), end_date=date(2026, 12, 31))
        self.cash = ChartOfAccount.objects.create(entity=self.entity, account_code="1000", account_name="Cash", account_type=ChartOfAccount.AccountType.ASSET)
        self.sales = ChartOfAccount.objects.create(entity=self.entity, account_code="4000", account_name="Sales revenue", account_type=ChartOfAccount.AccountType.REVENUE)

    def test_balanced_journal_entry_posts(self):
        entry = post_journal_entry(
            entity=self.entity, period=self.period, entry_number="JE-001",
            entry_date=date(2026, 12, 1), description="Cash sale",
            lines=[
                {"account": self.cash, "debit": "10000", "credit": "0"},
                {"account": self.sales, "debit": "0", "credit": "10000"},
            ],
        )
        self.assertEqual(entry.status, "posted")
        self.assertEqual(entry.lines.count(), 2)

    def test_unbalanced_entry_is_rejected(self):
        with self.assertRaises(ValidationError):
            post_journal_entry(
                entity=self.entity, period=self.period, entry_number="JE-BAD",
                entry_date=date(2026, 12, 1), description="Unbalanced",
                lines=[{"account": self.cash, "debit": "100", "credit": "0"}, {"account": self.sales, "debit": "0", "credit": "90"}],
            )
