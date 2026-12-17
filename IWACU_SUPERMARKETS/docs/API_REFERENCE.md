# IWACU API Reference (initial endpoint set)

Base URL during local development: `http://127.0.0.1:8000/api/v1/`

## Authentication

### Register
`POST auth/register/`

```json
{
  "email": "customer@example.com",
  "password": "a-strong-password",
  "first_name": "Aline",
  "last_name": "Example",
  "phone_number": "+2507..."
}
```

### Login
`POST auth/login/`

```json
{
  "email": "customer@example.com",
  "password": "a-strong-password",
  "device_name": "Web browser"
}
```

The response contains a bearer token. Send it on protected requests:

```http
Authorization: Bearer <token>
```

### Current account
`GET auth/me/`

Returns the authenticated user and their supermarket memberships.

### Logout
`POST auth/logout/`

Deactivates the bearer token used for the request.

## Public catalogue

- `GET categories/`
- `GET brands/`
- `GET products/`
- `GET listings/`

Catalog endpoints support DRF search where configured. `listings/` can be filtered with `?branch=<branch UUID>` or `?supermarket=<supermarket UUID>`.

## Shopping cart

### Get active cart
`GET cart/`

### Add a listing
`POST cart/`

```json
{
  "listing": "<branch listing UUID>",
  "quantity": "2"
}
```

### Change quantity
`PATCH cart/items/<cart item UUID>/`

```json
{ "quantity": "3" }
```

### Remove item
`DELETE cart/items/<cart item UUID>/`

## Checkout and orders

### Checkout
`POST checkout/`

Optional request header for safe retries:

```http
Idempotency-Key: <unique client-generated value>
```

Optional body:

```json
{ "customer_note": "Please call on arrival." }
```

A single checkout can create separate orders for each branch represented in the cart. Stock is reserved by branch/location. Repeating the same idempotency key for the same customer returns the existing checkout.

### Customer order list
`GET orders/`

Returns only orders belonging to the authenticated customer.

## Customer addresses

`/addresses/` supports authenticated CRUD operations scoped to the current user. The writable address fields are defined by `CustomerAddressSerializer` in `api/serializers.py`.

## Supermarket branch listing

`GET business/branches/` requires an active supermarket membership with the `branches.view` permission. Select the membership using either header:

```http
X-Supermarket-Membership: <membership UUID>
```

or:

```http
X-Supermarket-ID: <supermarket UUID>
```

The server only resolves memberships belonging to the authenticated user.

## Platform supermarket listing

`GET platform/supermarkets/` requires the platform permission `platform.partners.view` (the Super Admin has all active platform permissions).

## Notes for frontend integration

- UUID values are serialized as strings.
- Money and decimal quantities should be sent as decimal strings, not JavaScript floating-point calculations.
- Authenticated requests use the bearer token.
- Supermarket-context requests must select a membership and must not trust a supermarket ID supplied by the client without server-side membership validation.
- API endpoints for every internal ERP model have not yet been exposed. Add each screen's endpoints with explicit serializers, tenant-filtered querysets, service-layer writes, and access-control permissions.
