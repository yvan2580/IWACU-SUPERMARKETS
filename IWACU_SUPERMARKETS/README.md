# IWACU SUPERMARKETS — Django Backend

A multi-supermarket marketplace and supermarket business-management backend. This project preserves the existing Session 1 Django applications and adds the core domain models and service foundations for catalog, inventory, procurement, marketplace checkout, POS, payments, delivery, customers, HR, accounting, platform operations, communication, support, and API access.

## Database

**SQLite only.** The project is configured with `django.db.backends.sqlite3` and uses `db.sqlite3` beside `manage.py`. There is no PostgreSQL configuration, PostgreSQL package, or PostgreSQL setup in this project.

The ZIP includes the current SQLite database so the existing development accounts, Super Admin assignment, permission catalogue, and applied migration state are retained. Back it up before running migrations or making major changes. The `.gitignore` intentionally excludes `db.sqlite3` from normal Git commits.

## Applications

- `accounts`: UUID-based custom user model with email login.
- `supermarkets`: supermarkets, branches, memberships, departments, positions, employees, branch assignments.
- `access_control`: platform and supermarket roles, permissions, assignment services, authorization checks.
- `audit`: append-oriented audit event records.
- `catalog`: categories, brands, units, tax categories/rates, products, variants, attributes, images, tenant products, branch listings, price history.
- `inventory`: locations, balances, movements, reservations, transfers, adjustments, counts, batches.
- `procurement`: suppliers, purchase orders, goods receipts, bills, supplier payments and returns.
- `marketplace`: carts, multi-branch checkout, separate supermarket orders, order history, coupons, returns.
- `sales`: registers, register sessions, cash movements and POS sale records.
- `payments`: payment methods, payments, allocations, refunds, webhook events.
- `delivery`: zones, fee rules, partners, deliveries, assignments and tracking events.
- `customers`: customer profiles/addresses, tenant customer records, groups, loyalty, wishlists and reviews.
- `hr`: contracts, shifts, attendance, leave, payroll runs and components.
- `accounting`: accounting entities, chart of accounts, periods, journals, expenses, invoices and reconciliation.
- `platform_ops`: partner applications/agreements, subscriptions, commissions, settlements and payouts.
- `communications`: notifications, preferences and templates.
- `support`: support categories, tickets, messages and attachments.
- `api`: API tokens, authentication, serializers, views and versioned routes.

## Windows setup (VS Code PowerShell)

From the folder containing `manage.py`, activate your virtual environment and run:

```powershell
python -m pip install -r requirements.txt
python manage.py check
python manage.py showmigrations
python manage.py migrate
python manage.py seed_access_control
python manage.py seed_reference_data
python manage.py test
python manage.py runserver
```

Do not remove or ignore migration files. They are part of the source code and must be committed to Git. The current SQLite file is included for continuation; if you instead start from a blank database, `migrate` creates the schema and the seed commands populate reference permissions and catalogue values.

### Initial Super Admin

The included database already contains the initial IWACU Super Admin assignment. Do not recreate it unnecessarily. For a completely fresh database, first run the migrations and `seed_access_control`, then run:

```powershell
python manage.py create_iwacu_superadmin
```

The command prompts for the account details and asks for an explicit confirmation before assigning the platform Super Admin role. IWACU Super Admin authority is separate from Django's built-in `is_superuser` flag.

To seed default roles for an already-created supermarket, run:

```powershell
python manage.py seed_supermarket_roles
```

## API setup and current endpoints

The API is mounted under `/api/v1/`. Install the requirements before running the project because the API uses Django REST Framework. Current endpoints include:

- `POST /api/v1/auth/register/` — register a user.
- `POST /api/v1/auth/login/` — issue a bearer token.
- `POST /api/v1/auth/logout/` — revoke the current bearer token.
- `GET /api/v1/auth/me/` — current user and supermarket memberships.
- `GET /api/v1/categories/`, `/brands/`, `/products/`, `/listings/` — public catalog browsing.
- `GET|POST /api/v1/cart/` — retrieve active cart or add a listing.
- `PATCH|DELETE /api/v1/cart/items/<uuid>/` — change or remove a cart item.
- `POST /api/v1/checkout/` — create a checkout that splits into branch-specific supermarket orders.
- `GET /api/v1/orders/` — customer's orders.
- `/api/v1/addresses/` — authenticated customer's addresses.
- `GET /api/v1/business/branches/` — branches for the selected active supermarket membership.
- `GET /api/v1/platform/supermarkets/` — platform partner listing, subject to permission checks.

Send `Authorization: Bearer <token>` on authenticated API requests. For supermarket-scoped requests, send `X-Supermarket-Membership: <membership UUID>`; the API verifies that this membership belongs to the authenticated user.

The project also contains service-layer workflows for stock, receiving, POS sales, payments/refunds, delivery, journals, payroll, partner approval and commission calculation. The API currently exposes the customer-facing and initial administration endpoints listed above; not every internal model/service yet has a dedicated frontend CRUD endpoint. Those endpoints should be added with the frontend's actual screen/workflow requirements and the same tenant permission checks.

See `docs/API_REFERENCE.md` for example request bodies and headers.

## Security and configuration

- Set `IWACU_SECRET_KEY` to a strong random value outside development.
- Set `IWACU_DEBUG=0` and configure `IWACU_ALLOWED_HOSTS` before deployment.
- Configure email credentials, provider credentials, HTTPS, allowed frontend origins, backups and monitoring for the deployment environment.
- Do not commit `.env`, database passwords, API secrets, virtual environments, or local `db.sqlite3`.
- Keep Django migration files in Git.
- The audit model is intended for application-level append-only records; it is not a tamper-proof external audit ledger.
- SQLite is retained for the current development stage. It has different write-concurrency behavior from server databases; test the real workload before treating this as a production multi-cashier database.

## Integrations not activated by this source package

Payment gateways, mobile-money providers, SMS/push providers, external delivery providers, and production email require credentials and provider-specific adapters. The models and internal workflow foundations are included, but these third-party accounts/connections are not activated by the project ZIP.

## Verification

The domain/model and service test suite was run against SQLite: **31 tests passed**. The Python files were syntax-compiled, and Django reported no model/migration changes after migration generation. The API code requires installing `djangorestframework` from `requirements.txt`; its HTTP endpoints should then be smoke-tested in your local environment before frontend integration.
