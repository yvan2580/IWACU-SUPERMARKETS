# IWACU SUPERMARKETS Backend — Local Setup

## Database

The project currently uses **SQLite**. Do not configure PostgreSQL for this development environment.

The database configuration is in `IWACU_SUPERMARKETS/settings.py` and uses `django.db.backends.sqlite3`. Keep the local `db.sqlite3` file out of Git because it contains machine-specific development records.

## Install and run

From the folder containing `manage.py`, activate the project's virtual environment and install the packages:

```powershell
python -m pip install -r requirements.txt
```

Apply migrations:

```powershell
python manage.py migrate
```

Seed platform permissions and built-in platform roles:

```powershell
python manage.py seed_access_control
```

Seed the default roles for each supermarket after its initial setup:

```powershell
python manage.py seed_supermarket_roles
```

Run the development server:

```powershell
python manage.py runserver 127.0.0.1:8000
```

Public API health endpoint:

```text
http://127.0.0.1:8000/api/v1/health/
```

API reference: see `API_REFERENCE.md`.

## Django Admin and IWACU Super Admin

These are separate authorities:

- Django Admin login requires a Django staff/superuser account, created with `python manage.py createsuperuser`.
- IWACU platform administration uses the custom `PlatformUserRole` / `super-admin` RBAC assignment.

Do not grant `is_superuser=True` to the IWACU Super Admin merely to make the business role work.

## Frontend CORS

The API supports configured CORS origins through `IWACU_CORS_ALLOWED_ORIGINS`. Set this to the exact frontend origins (scheme + hostname, no path), comma-separated. For example:

```text
IWACU_CORS_ALLOWED_ORIGINS=http://127.0.0.1:5500,http://localhost:5500,https://yvan2580.github.io
```

For tenant dashboard requests, the frontend must also be permitted to send `X-Supermarket-Membership`. The API's CORS middleware already allows this header.

`IWACU_ALLOWED_HOSTS` is a comma-separated list of hostnames accepted by Django. For a secure tunnel or hosted backend, add the backend hostname without `https://` or a path.

Never commit `.env`, API tokens, passwords, or `db.sqlite3`.

## Automated tests

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
```

The settings use a fast password hasher only when running Django's test command. Normal development and production authentication continue using Django's configured password hasher.

## External integrations not yet configured

The API exposes payment initiation, refund review, subscription/settlement records and notifications, but it does not yet connect to a real payment provider, mobile-money provider, SMS gateway or production email service. An initiated payment must not be treated as successful until a provider-specific signed callback is implemented and verified.
