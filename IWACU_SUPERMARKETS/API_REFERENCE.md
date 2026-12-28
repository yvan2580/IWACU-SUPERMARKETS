# IWACU SUPERMARKETS — Backend API Reference

**API version:** v1  
**Framework:** Django REST Framework  
**Database:** SQLite (the current development database)  
**Base path:** `/api/v1/`

This document describes the API routes currently implemented in the Django project. It distinguishes ordinary resource endpoints from workflow operations and from integrations that still require an external provider.

## 1. Base URL and authentication

Local development:

```text
http://127.0.0.1:8000/api/v1/
```

Production/staging should use the HTTPS hostname assigned to the deployed backend or secure tunnel, for example:

```text
https://<backend-hostname>/api/v1/
```

### Bearer authentication

1. Register a customer with `POST /auth/register/`.
2. Log in with `POST /auth/login/`.
3. Save the returned token in the frontend's approved token storage.
4. Send it with protected requests:

```http
Authorization: Bearer <token>
```

Logout uses `POST /auth/logout/` and revokes the current token. The profile endpoint is `GET /auth/me/`.

### Selecting a supermarket context

Business/tenant APIs require an active supermarket membership. Send:

```http
X-Supermarket-Membership: <membership-uuid>
```

The same UUID may be supplied as `?membership=<uuid>`. If the authenticated user has exactly one active supermarket membership, the backend selects it automatically. If the user has multiple active memberships and does not select one, tenant-scoped endpoints deny the request rather than guessing.

The selected membership is used to scope data. A user cannot use a membership from one supermarket to access another supermarket's branches, employees, inventory, orders or finance records.

### Idempotency

For checkout and payment initiation, send a unique `Idempotency-Key` header when retrying a request. Reusing the same key returns the original result; using it for a different request is rejected.

## 2. Common HTTP behavior

| Method | Use |
|---|---|
| `GET` | List or retrieve resources |
| `POST` | Create a resource or execute a workflow action |
| `PUT` / `PATCH` | Update an editable resource |
| `DELETE` | Available only on selected customer-owned resources, such as cart items and saved addresses |

Most generic tenant and platform resource APIs intentionally do **not** expose hard deletion. Use status fields, suspension, termination, cancellation or revocation for operational records so historical records remain available.

Common response codes include `200`, `201`, `204`, `400`, `401`, `403`, `404` and `409` where relevant. Validation errors are returned as JSON.

## 3. Health and public marketplace APIs

These endpoints are public unless noted otherwise.

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health/` | API and database health check |
| GET | `/categories/` | Active product categories |
| GET | `/brands/` | Active brands |
| GET | `/products/` | Active global product catalogue |
| GET | `/products/{id}/` | One product and its variants |
| GET | `/variants/` | Active product variants |
| GET | `/listings/` | Active online branch listings |
| GET | `/businesses/` | Active partner supermarkets |
| GET | `/branches/` | Active branches; optional `?supermarket=<uuid>` |
| GET | `/payment-methods/` | Active platform-wide payment methods; add `?supermarket=<uuid>` to include that supermarket's active methods |
| GET | `/support/categories/` | Active support categories |
| GET | `/reviews/` | Approved product reviews |
| POST | `/reviews/` | Submit a review for an order item the customer actually purchased and received |

A product is the shared catalogue record. A `BranchListing` is the supermarket/branch-specific offer, including its selling price and availability. Frontend product cards and checkout should use listing IDs, not just global product IDs.

## 4. Authentication and customer APIs

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/auth/register/` | Register a customer account |
| POST | `/auth/login/` | Authenticate and issue a Bearer token |
| POST | `/auth/logout/` | Revoke the current API token |
| GET | `/auth/me/` | Current authenticated user and memberships |
| GET / PATCH | `/customers/profile/` | Retrieve/update customer profile |
| GET / POST / PUT / PATCH / DELETE | `/addresses/` | Customer-owned saved addresses |
| GET / POST / PUT / PATCH / DELETE | `/wishlists/` | Customer-owned wishlists |
| GET / POST / DELETE | `/wishlist-items/` | Items in the customer's own wishlists |
| GET | `/orders/` | Orders belonging to the authenticated customer |
| GET | `/orders/{id}/` | Customer order detail, items, delivery address snapshots and status history |
| POST | `/orders/{id}/cancel/` | Cancel an order when its current state permits cancellation |
| GET | `/my-checkouts/` | Customer's combined marketplace checkouts |
| GET / POST | `/my-returns/` | List or request a return for the customer's delivered/completed order |
| GET / POST | `/my-return-items/` | Return-item quantities belonging to the customer's own return request |
| POST | `/marketplace/coupons/validate/` | Validate a coupon against the current active cart |
| GET | `/my-payments/` | Payments belonging to the customer |
| POST | `/payments/create/` | Create an initiated payment against the customer's checkout |
| GET | `/my-refunds/` | Customer refund requests |
| POST | `/payments/refund-request/` | Request a refund for the customer's own order |
| GET / PATCH | `/customers/notification-preferences/` | Customer notification preferences |
| GET | `/notifications/` | Customer's own notifications |
| GET | `/notifications/{id}/` | One of the customer's notifications |
| POST | `/notifications/{id}/mark_read/` | Mark one notification as read |
| POST | `/notifications/mark_all_read/` | Mark all the customer's notifications as read |

### Cart and checkout

| Method | Endpoint | Purpose |
|---|---|---|
| GET / POST | `/cart/` | Retrieve the active server-side cart or add/update a cart item according to the view's request format |
| PATCH / DELETE | `/cart/items/{item_uuid}/` | Update quantity or remove a cart item |
| POST | `/checkout/` | Create a combined checkout and separate supermarket orders |

Checkout accepts `customer_note`, optional saved `address` UUID and optional `coupon_code`. If no address is supplied, the customer's default saved address is copied to the generated supermarket orders when one exists. The service reserves stock atomically and rejects the checkout if a branch does not have enough available stock.

Coupon validation is implemented and checkout applies a valid coupon, distributes the discount across generated supermarket orders and records a redemption.

## 5. Supermarket management APIs

All endpoints in this section require authentication, an active membership and the relevant supermarket RBAC permission. Include `X-Supermarket-Membership` when the user belongs to more than one supermarket.

### Business profile, branches, members and workforce

| Method | Endpoint | Permission | Purpose |
|---|---|---|---|
| GET | `/business/overview/` | `branches.view` | Summary counts for the selected supermarket |
| GET / PATCH | `/business/profile/` | `branches.view` / `branches.manage` | View or update business contact/profile fields |
| GET / POST / PUT / PATCH | `/business/memberships/` | `memberships.view` / `memberships.manage` | Manage memberships; use status changes to revoke/suspend access |
| GET / POST / PUT / PATCH | `/business/departments/` | `employees.view` / `employees.update` | Departments |
| GET / POST / PUT / PATCH | `/business/job-positions/` | `employees.view` / `employees.update` | Job positions |
| GET / POST / PUT / PATCH | `/business/employees/` | `employees.view`, `employees.create`, `employees.update` | Employee records |
| POST | `/business/employees/{id}/terminate/` | `employees.terminate` | Terminate an employee without deleting employment history |
| GET / POST / PUT / PATCH | `/business/employee-branch-assignments/` | `employees.view` / `employees.update` | Assign an employee to branches |
| GET / POST / PUT / PATCH | `/business/manage/branches/` | `branches.view` / `branches.manage` | Create and manage branches |
| GET | `/business/orders/` | `orders.view` | Orders belonging to the selected supermarket |
| POST | `/business/orders/{id}/transition/` | `orders.manage` | Apply a valid order-status transition |
| GET | `/business/returns/` | `orders.view` | Customer return requests for this supermarket |
| POST | `/business/returns/{id}/approve/` | `orders.manage` | Approve a return request |
| POST | `/business/returns/{id}/reject/` | `orders.manage` | Reject a return request |

### Supermarket catalogue and listings

| Method | Endpoint | Permission | Purpose |
|---|---|---|---|
| GET / POST / PUT / PATCH | `/tenant-products/` | `catalog.view` / `catalog.manage` | Attach global product variants to a supermarket |
| GET / POST / PUT / PATCH | `/manage/listings/` | `catalog.view` / `listings.manage` | Manage branch-specific product listings |
| POST / PATCH | `/manage/listings/{id}/change-price/` | `pricing.manage` | Change a listing price through the price-history service |
| GET | `/catalog/price-history/` | `pricing.manage` | View price changes for the selected supermarket |

Global categories, brands, units, tax categories, products, attributes, attribute values and images are managed through the platform catalogue routes below.

## 6. Inventory APIs

All endpoints are tenant-scoped.

| Method | Endpoint | Permission | Purpose |
|---|---|---|---|
| GET / POST / PUT / PATCH | `/inventory/locations/` | `inventory.view` / `inventory.adjust` | Branch inventory locations |
| GET | `/inventory/stock-balances/` | `inventory.view` | Current stock balances |
| GET | `/inventory/reservations/` | `inventory.view` | Stock reserved for orders |
| GET | `/inventory/stock-movements/` | `inventory.view` | Stock movement history |
| POST | `/inventory/stock-movements/create/` | `inventory.adjust` | Record a validated stock movement via the inventory service |
| GET / POST / PUT / PATCH | `/inventory/stock-transfers/` | `inventory.view` / `inventory.transfer` | Create and inspect stock transfers |
| POST | `/inventory/stock-transfers/{id}/approve/` | `inventory.transfer` | Approve a requested transfer |
| POST | `/inventory/stock-transfers/{id}/receive/` | `inventory.transfer` | Receive and post the transfer using the inventory service |
| GET / POST / PUT / PATCH | `/inventory/stock-transfer-items/` | `inventory.view` / `inventory.transfer` | Transfer lines |
| GET / POST / PUT / PATCH | `/inventory/stock-adjustments/` | `inventory.view` / `inventory.adjust` | Draft stock adjustments |
| POST | `/inventory/stock-adjustments/{id}/approve/` | `inventory.adjust` | Apply approved adjustment lines as stock movements |
| GET / POST / PUT / PATCH | `/inventory/stock-adjustment-items/` | `inventory.view` / `inventory.adjust` | Adjustment lines |
| GET / POST / PUT / PATCH | `/inventory/stock-counts/` | `inventory.view` / `inventory.count` | Create physical stock counts |
| POST | `/inventory/stock-counts/{id}/submit/` | `inventory.count` | Submit a count for approval |
| POST | `/inventory/stock-counts/{id}/approve/` | `inventory.count` | Apply variances to stock balances |
| GET / POST / PUT / PATCH | `/inventory/stock-count-items/` | `inventory.view` / `inventory.count` | Count item quantities |
| GET / POST / PUT / PATCH | `/inventory/product-batches/` | `inventory.view` / `inventory.adjust` | Batch and expiry tracking |
| GET / POST / PUT / PATCH | `/inventory/batch-stock/` | `inventory.view` / `inventory.adjust` | Batch stock by location |

## 7. Procurement APIs

All endpoints are restricted to the selected supermarket.

| Method | Endpoint | Permission | Purpose |
|---|---|---|---|
| GET / POST / PUT / PATCH | `/procurement/suppliers/` | `procurement.view` / `procurement.manage` | Suppliers |
| GET / POST / PUT / PATCH | `/procurement/supplier-products/` | `procurement.view` / `procurement.manage` | Supplier product catalogues |
| GET / POST / PUT / PATCH | `/procurement/purchase-orders/` | `procurement.view` / `procurement.manage` | Purchase orders |
| POST | `/procurement/purchase-orders/{id}/submit/` | `procurement.manage` | Submit a draft purchase order |
| POST | `/procurement/purchase-orders/{id}/approve/` | `procurement.manage` | Approve a submitted purchase order |
| POST | `/procurement/purchase-orders/{id}/cancel/` | `procurement.manage` | Cancel an eligible purchase order |
| GET / POST / PUT / PATCH | `/procurement/purchase-order-items/` | `procurement.view` / `procurement.manage` | Purchase order lines; totals are recalculated by the API |
| GET / POST / PUT / PATCH | `/procurement/goods-receipts/` | `procurement.view` / `procurement.receive` | Goods receipts |
| POST | `/procurement/goods-receipts/{id}/post_receipt/` | `procurement.receive` | Post receipt and update stock through the procurement service |
| GET / POST / PUT / PATCH | `/procurement/goods-receipt-items/` | `procurement.view` / `procurement.receive` | Received quantities |
| GET / POST / PUT / PATCH | `/procurement/supplier-bills/` | `procurement.view` / `procurement.manage` | Supplier bills |
| POST | `/procurement/supplier-bills/{id}/approve/` | `procurement.manage` | Approve a draft supplier bill |
| GET / POST / PUT / PATCH | `/procurement/supplier-bill-items/` | `procurement.view` / `procurement.manage` | Supplier bill lines |
| GET / POST | `/procurement/supplier-payments/` | `procurement.view` / `procurement.manage` | Record supplier payment and update bill balance/status |
| GET / POST / PUT / PATCH | `/procurement/supplier-returns/` | `procurement.view` / `procurement.manage` | Supplier returns |
| GET / POST / PUT / PATCH | `/procurement/supplier-return-items/` | `procurement.view` / `procurement.manage` | Supplier return lines |

## 8. POS and sales APIs

| Method | Endpoint | Permission | Purpose |
|---|---|---|---|
| GET / POST / PUT / PATCH | `/sales/cash-registers/` | `sales.view` / `sales.create` | Cash registers |
| GET / POST | `/sales/register-sessions/` | `sales.view` / `sales.create` | Open a register session |
| POST | `/sales/register-sessions/{id}/close/` | `sales.create` | Close the session and record closing cash |
| GET / POST / PUT / PATCH | `/sales/cash-movements/` | `sales.view` / `sales.create` | Cash drawer movements |
| GET | `/sales/receipts/` | `sales.view` | POS sale records |
| POST | `/sales/pos/` | `sales.create` | Process a POS sale against a register session and active payment method |

For POS cash payments, the API records the payment as received and creates a cash-in movement. Non-cash POS methods remain initiated until an external terminal/provider confirms them.

## 9. Payments and refunds

| Method | Endpoint | Permission | Purpose |
|---|---|---|---|
| GET | `/payment-methods/` | Public | Active platform payment methods |
| GET / POST / PUT / PATCH | `/business/payment-methods/` | `payments.view` / `payments.record` | Supermarket payment methods |
| POST | `/payments/create/` | Authenticated customer | Create an initiated payment for a checkout |
| GET | `/my-payments/` | Authenticated customer | Customer payment history |
| GET | `/business/payments/` | `payments.view` | Supermarket payment records |
| GET | `/business/payment-allocations/` | `payments.view` | Payment allocations |
| POST | `/payments/refund-request/` | Authenticated customer | Request a refund for an owned order |
| GET | `/my-refunds/` | Authenticated customer | Customer refund requests |
| GET | `/platform/refunds/` | `platform.finance.view` | Platform refund review queue |
| POST | `/platform/refunds/{id}/approve/` | `platform.payouts.manage` | Approve a requested refund |
| GET | `/business/refund-transactions/` | `payments.view` | Refund transaction history |

**Payment-provider limitation:** This API can create initiated payment records and record cash POS payments. It does not yet connect to MTN Mobile Money, Airtel Money, a card gateway or a signed provider webhook. Do not treat an initiated online payment as paid. A provider-specific integration and verified callback are required before real online payments can be completed.

## 10. Delivery APIs

| Method | Endpoint | Permission | Purpose |
|---|---|---|---|
| GET / POST / PUT / PATCH | `/delivery/zones/` | `delivery.view` / `delivery.manage` | Delivery zones |
| GET / POST / PUT / PATCH | `/delivery/fee-rules/` | `delivery.view` / `delivery.manage` | Zone fee rules |
| GET / POST / PUT / PATCH | `/delivery/partners/` | `delivery.view` / `delivery.manage` | Delivery partners |
| GET / POST / PUT / PATCH | `/delivery/deliveries/` | `delivery.view` / `delivery.manage` | Delivery records |
| POST | `/delivery/deliveries/{id}/assign/` | `delivery.manage` | Assign a delivery partner or employee |
| POST | `/delivery/deliveries/{id}/update_status/` | `delivery.manage` | Change delivery state and record an event |
| GET | `/delivery/assignments/` | `delivery.view` | Delivery assignments |
| GET | `/delivery/events/` | `delivery.view` | Delivery event history |

## 11. Customer management and loyalty APIs

All supermarket customer records are tenant-scoped.

| Method | Endpoint | Permission | Purpose |
|---|---|---|---|
| GET / POST / PUT / PATCH | `/customers/records/` | `customers.view` / `customers.manage` | Supermarket customer records |
| GET / POST / PUT / PATCH | `/customers/groups/` | `customers.view` / `customers.manage` | Customer groups |
| GET / POST / PUT / PATCH | `/customers/group-members/` | `customers.view` / `customers.manage` | Group membership |
| GET / POST / PUT / PATCH | `/customers/loyalty-programs/` | `customers.view` / `loyalty.manage` | Loyalty programmes |
| GET / POST / PUT / PATCH | `/customers/loyalty-accounts/` | `customers.view` / `loyalty.manage` | Loyalty accounts |
| GET | `/customers/loyalty-transactions/` | `customers.view` | Loyalty transaction history |

## 12. HR and payroll APIs

| Method | Endpoint | Permission | Purpose |
|---|---|---|---|
| GET / POST / PUT / PATCH | `/hr/contracts/` | `hr.view` / `hr.manage` | Employee contracts |
| GET / POST / PUT / PATCH | `/hr/shifts/` | `hr.view` / `hr.manage` | Work shifts |
| GET / POST / PUT / PATCH | `/hr/shift-assignments/` | `hr.view` / `hr.manage` | Employee shift assignments |
| GET / POST / PUT / PATCH | `/hr/attendance/` | `hr.view` / `hr.manage` | Attendance records |
| GET / POST / PUT / PATCH | `/hr/leave-types/` | `hr.view` / `hr.manage` | Leave types |
| GET / POST / PUT / PATCH | `/hr/leave-requests/` | `hr.view` / `hr.manage` | Leave requests |
| POST | `/hr/leave-requests/{id}/review/` | `hr.manage` | Approve or reject a pending leave request |
| GET / POST / PUT / PATCH | `/hr/payroll-runs/` | `payroll.view` / `payroll.manage` | Payroll runs |
| POST | `/hr/payroll-runs/{id}/prepare/` | `payroll.manage` | Generate payroll items from eligible contracts |
| POST | `/hr/payroll-runs/{id}/approve/` | `payroll.manage` | Approve a prepared payroll run |
| GET / POST / PUT / PATCH | `/hr/payroll-components/` | `payroll.view` / `payroll.manage` | Earnings and deduction components |
| GET / POST / PUT / PATCH | `/hr/payroll-items/` | `payroll.view` / `payroll.manage` | Employee payroll items |
| GET / POST / PUT / PATCH | `/hr/payroll-item-components/` | `payroll.view` / `payroll.manage` | Payroll item components |

Payroll approval is implemented; actual salary disbursement through a bank or mobile-money provider is not connected.

## 13. Accounting and finance APIs

| Method | Endpoint | Permission | Purpose |
|---|---|---|---|
| GET | `/finance/accounting-entities/` | `finance.view` | The selected supermarket accounting entity |
| GET / POST / PUT / PATCH | `/finance/chart-of-accounts/` | `finance.view` / `finance.journals.manage` | Chart of accounts |
| GET / POST / PUT / PATCH | `/finance/periods/` | `finance.view` / `finance.journals.manage` | Accounting periods |
| GET | `/finance/journal-entries/` | `finance.view` | Posted journal entries |
| POST | `/finance/journal-entries/post/` | `finance.journals.manage` | Validate and post a balanced journal entry |
| POST | `/finance/journal-entries/{id}/reverse/` | `finance.view` and service validation | Create a reversal entry |
| GET | `/finance/journal-lines/` | `finance.view` | Journal lines |
| GET / POST / PUT / PATCH | `/finance/accounts/` | `finance.view` / `finance.expenses.manage` | Financial accounts |
| GET / POST / PUT / PATCH | `/finance/expense-categories/` | `finance.view` / `finance.expenses.manage` | Expense categories |
| GET / POST / PUT / PATCH | `/finance/expenses/` | `finance.view` / `finance.expenses.manage` | Expenses |
| POST | `/finance/expenses/{id}/approve/` | `finance.expenses.manage` | Approve a draft expense |
| GET | `/finance/sales-invoices/` | `finance.view` | Sales invoices |
| GET | `/finance/transactions/` | `finance.view` | Financial transactions |
| GET / POST / PUT / PATCH | `/finance/bank-reconciliations/` | `finance.view` / `finance.reports.view` | Bank reconciliation records |
| GET / POST / PUT / PATCH | `/finance/bank-reconciliation-items/` | `finance.view` / `finance.reports.view` | Bank reconciliation lines |

Journal posting and reversal use the accounting service. Expense approval is recorded, but the automatic expense-to-journal posting workflow and full bank statement import/reconciliation integration still need further accounting workflow implementation.

## 14. IWACU platform administration APIs

These require platform-scoped permissions. The Super Admin has all active platform permissions through the custom IWACU RBAC check.

| Method | Endpoint | Permission | Purpose |
|---|---|---|---|
| GET | `/platform/overview/` | `platform.partners.view` | Platform summary |
| GET | `/platform/users/` | `platform.users.view` | Search/list user accounts (`?email=` supported) |
| POST | `/platform/users/{id}/suspend/` | `platform.users.suspend` | Suspend a user and revoke active API tokens |
| POST | `/platform/users/{id}/reactivate/` | Super Admin only | Reactivate a user |
| GET | `/platform/supermarkets/` | `platform.partners.view` | Partner supermarket list |
| POST | `/platform/supermarkets/{id}/suspend/` | `platform.partners.suspend` | Suspend a supermarket |
| POST | `/platform/supermarkets/{id}/reactivate/` | `platform.partners.suspend` | Reactivate a supermarket |
| GET / POST | `/platform/applications/` | Authenticated applicant; platform review permissions for actions | Submit/list partnership applications |
| POST | `/platform/applications/{id}/approve/` | `platform.partners.approve` | Approve an application and create the supermarket/initial branch/owner structures |
| POST | `/platform/applications/{id}/reject/` | `platform.partners.approve` | Reject an application |
| GET / POST / PUT / PATCH | `/platform/agreements/` | `platform.partners.view` / `platform.partners.approve` | Partnership agreements |
| GET / POST / PUT / PATCH | `/platform/subscription-plans/` | `platform.subscriptions.manage` | Subscription plans |
| GET / POST / PUT / PATCH | `/platform/subscriptions/` | `platform.subscriptions.manage` | Tenant subscriptions |
| GET / POST / PUT / PATCH | `/platform/subscription-invoices/` | `platform.subscriptions.manage` | Subscription invoices |
| GET / POST / PUT / PATCH | `/platform/commission-plans/` | `platform.commissions.manage` | Commission plans |
| GET / POST / PUT / PATCH | `/platform/commission-rules/` | `platform.commissions.manage` | Tenant commission rules |
| GET | `/platform/commission-entries/` | `platform.finance.view` | Commission ledger |
| POST | `/platform/commission-entries/calculate/` | `platform.commissions.manage` | Calculate commission for an order |
| GET / POST / PUT / PATCH | `/platform/payout-accounts/` | `platform.payouts.manage` | Supermarket payout accounts |
| GET / POST / PUT / PATCH | `/platform/settlements/` | `platform.finance.view` / `platform.payouts.manage` | Seller settlements |
| GET / POST / PUT / PATCH | `/platform/settlement-lines/` | `platform.finance.view` / `platform.payouts.manage` | Settlement lines |
| GET / POST / PUT / PATCH | `/platform/payouts/` | `platform.finance.view` / `platform.payouts.manage` | Payout records |

### Global catalogue administration

| Method | Endpoint | Permission |
|---|---|---|
| GET / POST / PUT / PATCH | `/platform/catalog/categories/` | `platform.catalog.manage` |
| GET / POST / PUT / PATCH | `/platform/catalog/brands/` | `platform.catalog.manage` |
| GET / POST / PUT / PATCH | `/platform/catalog/units/` | `platform.catalog.manage` |
| GET / POST / PUT / PATCH | `/platform/catalog/tax-categories/` | `platform.catalog.manage` |
| GET / POST / PUT / PATCH | `/platform/catalog/tax-rates/` | `platform.catalog.manage` |
| GET / POST / PUT / PATCH | `/platform/catalog/products/` | `platform.catalog.manage` |
| GET / POST / PUT / PATCH | `/platform/catalog/product-attributes/` | `platform.catalog.manage` |
| GET / POST / PUT / PATCH | `/platform/catalog/product-attribute-values/` | `platform.catalog.manage` |
| GET / POST / PUT / PATCH | `/platform/catalog/product-images/` | `platform.catalog.manage` |

## 15. Access control, support, notifications and audit APIs

| Method | Endpoint | Permission | Purpose |
|---|---|---|---|
| GET | `/access/permissions/` | Authenticated | Active permission catalogue; optional `?scope=platform` or `?scope=supermarket` |
| GET | `/access/platform-roles/` | `platform.admins.view` | Platform roles |
| GET / POST | `/access/platform-user-roles/` | `platform.admins.view`; creation/revocation are Super Admin only | Platform role assignments |
| POST | `/access/platform-user-roles/{id}/revoke/` | Super Admin only | Revoke a platform role assignment |
| GET / POST / PUT / PATCH | `/access/supermarket-roles/` | `roles.view` / `roles.manage` | Supermarket roles |
| POST | `/access/supermarket-roles/{id}/permissions/` | `roles.manage` plus permission-subset checks | Replace a role's allowed permissions |
| POST | `/access/supermarket-roles/{id}/assign/` | `roles.manage` plus permission-subset checks | Assign a role to a membership |
| POST | `/access/supermarket-roles/{id}/revoke/` | `roles.manage` plus permission-subset checks | Revoke a membership role |
| GET / POST / PATCH | `/support/tickets/` | Authenticated customer or support staff | Create/list/update support tickets |
| POST | `/support/tickets/{id}/assign/` | `platform.support.manage` | Assign a ticket |
| POST | `/support/tickets/{id}/status/` | `platform.support.manage` | Change support-ticket status |
| GET / POST | `/support/messages/` | Ticket owner or authorized support staff | Read/reply to support messages |
| GET | `/support/categories/` | Public | Active support categories |
| GET | `/audit/logs/` | `platform.audit.view` | Filter audit records by `action`, `scope` or `actor` |
| GET / POST / PUT / PATCH | `/platform/notification-templates/` | `platform.settings.manage` | Notification templates |

## 16. Important implementation boundaries

The API layer now exposes the existing domain models and key business workflows. The following integrations should not be mistaken for completed third-party functionality:

- **Online payment gateways:** payment initiation and internal payment records are implemented; provider-specific charge creation, signed webhooks, reconciliation and automatic successful-payment confirmation still need a chosen provider.
- **SMS/email delivery:** notification records/preferences/templates and application-level notification creation exist; an external SMS/email provider and production delivery worker are not configured.
- **Payroll disbursement:** payroll preparation and approval exist; actual bank/mobile-money salary payout is not connected.
- **File uploads:** product images/support attachments still require a production storage strategy and upload endpoint if uploads are needed directly from the frontend.
- **Accounting workflows:** balanced journal posting and reversal exist; the full automated posting of every operational transaction (expenses, supplier payments, payouts, payroll and marketplace sales) must be completed and reconciled before relying on the ledger for statutory accounts.

## 17. Frontend integration requirements

The frontend must:

1. Use one configurable API base URL ending in `/api/v1/`.
2. Use `Authorization: Bearer <token>` for protected calls.
3. Send `X-Supermarket-Membership` for users with multiple supermarket memberships.
4. Use `BranchListing` IDs to add products to a cart and submit checkout.
5. Handle `401` by clearing/re-authenticating the session, `403` as an authorization failure, `400` as validation feedback, and empty `results` as a legitimate empty state.
6. Avoid treating a pending/initiated payment as successful.

For GitHub Pages, the API URL must be a separate HTTPS backend hostname. The static site's `yvan2580.github.io` hostname must not be reused as the backend hostname, and the frontend must not point at `127.0.0.1` for remote users.
