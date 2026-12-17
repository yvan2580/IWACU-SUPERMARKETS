from getpass import getpass
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from access_control.models import Role, PlatformUserRole

class Command(BaseCommand):
    help = 'Creates the initial IWACU Super Admin.'
    @transaction.atomic
    def handle(self, *args, **options):
        User = get_user_model()
        email = input('Super Admin email: ').strip()
        if not email:
            raise CommandError('Email is required.')
        email = User.objects.normalize_email(email)
        user = User.objects.filter(
            email__iexact=email
        ).first()
        if user:
            confirmation = input(
                f'Use existing account {email}? (y/n): '
            ).strip().lower()
            if confirmation != 'y':
                raise CommandError('Operation cancelled.')
            if not user.is_active:
                raise CommandError('This account is inactive.')
        else:
            first_name = input('First name: ').strip()
            last_name = input('Last name: ').strip()
            password = getpass('Password: ')
            confirmation = getpass('Confirm password: ')
            if password != confirmation:
                raise CommandError('Passwords do not match.')
            candidate = User(
                email=email,
                first_name=first_name,
                last_name=last_name,
            )
            validate_password(password, candidate)

            user = User.objects.create_user(
                email=email,
                password=password,
                first_name=first_name,
                last_name=last_name,
                is_active=True,
            )
        try:
            role = Role.objects.get(
                code='super-admin',
                scope=Role.Scope.PLATFORM,
                supermarket__isnull=True,
                is_active=True,
            )
        except Role.DoesNotExist:
            raise CommandError(
                'Super Admin role not found. Run seed_access_control first.'
            )
        assignment, created = PlatformUserRole.objects.get_or_create(
            user=user,
            role=role,
            defaults={'is_active': True},
        )
        if not created and not assignment.is_active:
            raise CommandError(
                'This account already has an inactive Super Admin assignment.'
            )
        self.stdout.write(
            self.style.SUCCESS(
                f'{email} is now an IWACU Super Admin.'
            )
        )