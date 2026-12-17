# IWACU local frontend and backend

The static frontend in `./iwacu-site` calls the Django API at port 8000. It uses the current hostname so the frontend can run from either `localhost:5500` or `127.0.0.1:5500`.

## Start the backend

Use a Python environment that has the packages in `requirements.txt` installed, then run from `IWACU_SUPERMARKETS`:

```powershell
python manage.py migrate
python manage.py runserver 127.0.0.1:8000
```

Open `/admin/` on the Django server to review business registrations, activate approved businesses, and add/publish products. A business remains hidden from public discovery while its status is pending. New business signups choose whether they or Iwacu manage product listings.

## API used by the frontend

- `GET /api/businesses/` lists active businesses.
- `GET /api/businesses/<slug>/` returns one business and its published products.
- `GET /api/products/` lists published products from active businesses.
- `POST /api/auth/register/`, `POST /api/auth/login/`, `GET /api/auth/me/`, and `POST /api/auth/logout/` manage session accounts.
- `POST /api/requests/` stores product requests.
- `POST /api/orders/` creates one order containing products from multiple businesses. Order lines retain their business owner. Orders are stored as unpaid until a payment provider is connected.

The API uses Django session authentication and CSRF tokens. Development CORS is restricted to the two local frontend origins on port 5500. Set `DJANGO_SECRET_KEY` and `DJANGO_DEBUG=false` before any non-local deployment.
