from decimal import Decimal
from django.core.exceptions import ValidationError
from django.db import transaction
from hr.models import PayrollRun, PayrollItem, EmployeeContract
from supermarkets.models import Employee


@transaction.atomic
def prepare_payroll_run(*, payroll_run, actor=None):
    payroll_run = PayrollRun.objects.select_for_update().get(pk=payroll_run.pk)
    if payroll_run.status != PayrollRun.Status.DRAFT:
        raise ValidationError("Only draft payroll runs can be prepared.")
    if payroll_run.items.exists():
        raise ValidationError("This payroll run already contains items.")
    employees = Employee.objects.filter(
        membership__supermarket=payroll_run.supermarket,
        employment_status=Employee.EmploymentStatus.ACTIVE,
        membership__status="active",
        membership__user__is_active=True,
    ).select_related("membership")
    created = []
    for employee in employees:
        contract = EmployeeContract.objects.filter(
            employee=employee, is_current=True,
            start_date__lte=payroll_run.period_end,
        ).filter(models_q_end_date()).order_by("-start_date").first()
        if not contract:
            continue
        gross = Decimal(contract.base_salary)
        created.append(PayrollItem.objects.create(
            payroll_run=payroll_run, employee=employee,
            gross_salary=gross, total_deductions=Decimal("0"),
            net_salary=gross, currency=contract.currency,
        ))
    payroll_run.prepared_by = actor
    payroll_run.save(update_fields=["prepared_by", "updated_at"])
    return created


def models_q_end_date():
    from django.db.models import Q
    return Q(end_date__isnull=True) | Q(end_date__gte=__import__("django.utils.timezone", fromlist=["now"]).now().date())
