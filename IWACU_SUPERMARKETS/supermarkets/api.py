import json
import uuid
from decimal import Decimal

from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.http import JsonResponse
from django.utils import timezone
from django.utils.text import slugify
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

from .models import Branch, Order, OrderItem, Product, ProductRequest, Supermarket, TenantMembership


def _json_body(request):
    try:
        return json.loads(request.body or b'{}')
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None


def _error(message, status=400, *, fields=None):
    payload = {'error': message}
    if fields:
        payload['fields'] = fields
    return JsonResponse(payload, status=status)


def _branch_for(business):
    branches = list(business.branches.filter(status=Branch.Status.ACTIVE))
    return next((b for b in branches if b.is_headquarters), branches[0] if branches else None)


def _business_data(business, *, include_products=False):
    branch = _branch_for(business)
    location = ', '.join(filter(None, [
        branch.street_address if branch else '',
        branch.sector if branch else '',
        branch.district if branch else '',
        branch.province if branch else '',
        branch.country if branch else '',
    ]))
    data = {
        'id': str(business.id),
        'slug': business.slug,
        'name': business.business_name,
        'category': business.category,
        'location': location,
        'phone': (branch.phone_number if branch and branch.phone_number else business.contact_phone),
        'email': (branch.email if branch and branch.email else business.contact_email),
        'hours': (branch.opening_hours if branch and branch.opening_hours else business.opening_hours),
        'description': business.description,
        'product_count': business.products.filter(is_published=True).count(),
    }
    if include_products:
        data['products'] = [_product_data(p) for p in business.products.filter(is_published=True)]
    return data


def _product_data(product):
    return {
        'id': str(product.id),
        'slug': product.slug,
        'name': product.name,
        'category': product.category,
        'store': product.supermarket.business_name,
        'store_id': str(product.supermarket_id),
        'store_slug': product.supermarket.slug,
        'unit': product.unit_label,
        'price': str(product.price),
        'stock': product.stock_quantity,
        'description': product.description,
        'image_url': product.image_url,
        'telemetry': 'Available at store' if product.stock_quantity else 'Currently unavailable',
    }


@require_GET
@ensure_csrf_cookie
def csrf_token(request):
    from django.middleware.csrf import get_token

    return JsonResponse({'csrfToken': get_token(request)})


@require_GET
def businesses(request):
    queryset = Supermarket.objects.filter(status=Supermarket.Status.ACTIVE).prefetch_related(
        'branches', 'products'
    )
    category = request.GET.get('category', '').strip()
    query = request.GET.get('q', '').strip()
    if category and category.lower() != 'all':
        queryset = queryset.filter(category__iexact=category)
    if query:
        queryset = queryset.filter(
            models.Q(business_name__icontains=query)
            | models.Q(category__icontains=query)
            | models.Q(description__icontains=query)
            | models.Q(branches__district__icontains=query)
            | models.Q(branches__sector__icontains=query)
            | models.Q(branches__street_address__icontains=query)
        ).distinct()
    return JsonResponse({'results': [_business_data(item) for item in queryset]})


@require_GET
def business_detail(request, slug):
    try:
        business = Supermarket.objects.prefetch_related('branches', 'products').get(
            slug=slug, status=Supermarket.Status.ACTIVE
        )
    except Supermarket.DoesNotExist:
        return _error('Business not found.', 404)
    return JsonResponse(_business_data(business, include_products=True))


@require_GET
def products(request):
    queryset = Product.objects.filter(
        is_published=True, supermarket__status=Supermarket.Status.ACTIVE
    ).select_related('supermarket')
    business_slug = request.GET.get('business', '').strip()
    category = request.GET.get('category', '').strip()
    query = request.GET.get('q', '').strip()
    if business_slug:
        queryset = queryset.filter(supermarket__slug=business_slug)
    if category and category.lower() != 'all':
        queryset = queryset.filter(category__iexact=category)
    if query:
        queryset = queryset.filter(
            models.Q(name__icontains=query)
            | models.Q(category__icontains=query)
            | models.Q(description__icontains=query)
            | models.Q(supermarket__business_name__icontains=query)
        )
    return JsonResponse({'results': [_product_data(item) for item in queryset]})


def _unique_business_slug(name):
    base = slugify(name)[:165] or 'business'
    candidate = base
    while Supermarket.objects.filter(slug=candidate).exists():
        candidate = f'{base[:150]}-{uuid.uuid4().hex[:8]}'
    return candidate


@require_POST
def register(request):
    payload = _json_body(request)
    if not isinstance(payload, dict):
        return _error('Request body must be valid JSON.')
    full_name = str(payload.get('full_name', '')).strip()
    email = str(payload.get('email', '')).strip().lower()
    password = str(payload.get('password', ''))
    account_type = str(payload.get('account_type', 'customer')).strip()
    if not full_name or not email or not password:
        return _error('Name, email, and password are required.')
    if account_type not in {'customer', 'business'}:
        return _error('Choose a valid account type.')
    User = get_user_model()
    if User.objects.filter(email__iexact=email).exists():
        return _error('An account with this email already exists.', 409, fields={'email': 'already_registered'})

    first_name, _, last_name = full_name.partition(' ')
    user = User(email=email, first_name=first_name, last_name=last_name)
    try:
        validate_password(password, user)
    except ValidationError as exc:
        return _error('Choose a stronger password.', fields={'password': list(exc.messages)})

    business_name = str(payload.get('business_name', '')).strip()
    category = str(payload.get('business_category', '')).strip()
    phone = str(payload.get('business_phone', '')).strip()
    district = str(payload.get('district', '')).strip()
    sector = str(payload.get('sector', '')).strip()
    street = str(payload.get('street_address', '')).strip()
    hours = str(payload.get('opening_hours', '')).strip()
    description = str(payload.get('business_description', '')).strip()
    listing_management = str(payload.get('listing_management', 'business')).strip()
    if account_type == 'business':
        required = {
            'business_name': business_name,
            'business_category': category,
            'business_phone': phone,
            'district': district,
            'opening_hours': hours,
        }
        missing = [key for key, value in required.items() if not value]
        if missing:
            return _error('Complete the required business details.', fields={key: 'required' for key in missing})
        if listing_management not in {'business', 'iwacu'}:
            return _error('Choose who will manage product listings.')

    with transaction.atomic():
        user.set_password(password)
        user.save()
        business_id = None
        if account_type == 'business':
            business = Supermarket.objects.create(
                business_name=business_name,
                slug=_unique_business_slug(business_name),
                contact_email=email,
                contact_phone=phone,
                category=category,
                opening_hours=hours,
                description=description,
                listing_management=listing_management,
                status=Supermarket.Status.PENDING,
            )
            Branch.objects.create(
                supermarket=business,
                branch_name=f'{business_name} main location',
                branch_code='HQ',
                phone_number=phone,
                email=email,
                district=district,
                sector=sector,
                street_address=street,
                opening_hours=hours,
                is_headquarters=True,
            )
            TenantMembership.objects.create(
                user=user,
                supermarket=business,
                status=TenantMembership.Status.ACTIVE,
                joined_at=timezone.now(),
            )
            business_id = str(business.id)

    login(request, user)
    return JsonResponse({
        'user': {'id': str(user.id), 'name': full_name, 'email': user.email},
        'account_type': account_type,
        'business_id': business_id,
        'business_status': 'pending' if business_id else None,
    }, status=201)


@require_POST
def sign_in(request):
    payload = _json_body(request)
    if not isinstance(payload, dict):
        return _error('Request body must be valid JSON.')
    email = str(payload.get('email', '')).strip().lower()
    password = str(payload.get('password', ''))
    user = authenticate(request, email=email, password=password)
    if user is None:
        return _error('Email or password is incorrect.', 401)
    login(request, user)
    return JsonResponse({'user': {'id': str(user.id), 'name': user.get_full_name(), 'email': user.email}})


@require_GET
def current_user(request):
    if not request.user.is_authenticated:
        return _error('You are not signed in.', 401)
    return JsonResponse({
        'user': {
            'id': str(request.user.id),
            'name': request.user.get_full_name(),
            'email': request.user.email,
        }
    })


@require_POST
def sign_out(request):
    logout(request)
    return JsonResponse({'signed_out': True})


@require_POST
def create_product_request(request):
    payload = _json_body(request)
    if not isinstance(payload, dict):
        return _error('Request body must be valid JSON.')
    product_name = str(payload.get('product_name', '')).strip()
    category = str(payload.get('category', '')).strip()
    quantity = str(payload.get('quantity', '')).strip()
    fulfillment = str(payload.get('fulfillment', '')).strip()
    note = str(payload.get('fulfillment_note', '')).strip()
    preferred_window = str(payload.get('preferred_window', '')).strip()
    if not all([product_name, category, quantity, fulfillment, note]):
        return _error('Complete the product, quantity, fulfillment, and location details.')
    if fulfillment not in ProductRequest.Fulfillment.values:
        return _error('Choose delivery or store pickup.')
    product_request = ProductRequest.objects.create(
        reference=f'RQ-{uuid.uuid4().hex[:10].upper()}',
        customer=request.user if request.user.is_authenticated else None,
        product_name=product_name[:180],
        category=category[:100],
        quantity=quantity[:80],
        fulfillment=fulfillment,
        preferred_window=preferred_window[:80],
        fulfillment_note=note[:255],
    )
    return JsonResponse({
        'reference': product_request.reference,
        'product': product_request.product_name,
        'category': product_request.category,
        'quantity': product_request.quantity,
        'fulfillment': product_request.get_fulfillment_display(),
        'address': product_request.fulfillment_note,
        'window': product_request.preferred_window,
        'status': product_request.get_status_display(),
    }, status=201)


@require_POST
def create_order(request):
    payload = _json_body(request)
    if not isinstance(payload, dict):
        return _error('Request body must be valid JSON.')
    name = str(payload.get('customer_name', '')).strip()
    phone = str(payload.get('customer_phone', '')).strip()
    address = str(payload.get('delivery_address', '')).strip()
    payment_method = str(payload.get('payment_method', '')).strip()
    items = payload.get('items')
    if not name or not phone or not isinstance(items, list) or not items:
        return _error('Name, phone, and at least one item are required.')
    if payment_method not in Order.PaymentMethod.values:
        return _error('Choose a valid payment method.')
    if len(items) > 50:
        return _error('A single order cannot contain more than 50 distinct items.')

    quantities = {}
    try:
        for item in items:
            product_id = str(item.get('product_id', ''))
            quantity = int(item.get('quantity', 0))
            uuid.UUID(product_id)
            if quantity < 1 or quantity > 99:
                raise ValueError
            quantities[product_id] = quantities.get(product_id, 0) + quantity
    except (AttributeError, TypeError, ValueError):
        return _error('Each item must have a valid product ID and quantity.')

    with transaction.atomic():
        product_rows = list(Product.objects.select_for_update().filter(
            id__in=quantities.keys(), is_published=True,
            supermarket__status=Supermarket.Status.ACTIVE,
        ).select_related('supermarket'))
        if len(product_rows) != len(quantities):
            return _error('One or more products are no longer available.', 409)
        for product in product_rows:
            if quantities[str(product.id)] > product.stock_quantity:
                return _error(f'Not enough stock for {product.name}.', 409)
        total = sum((product.price * quantities[str(product.id)] for product in product_rows), Decimal('0.00'))
        order = Order.objects.create(
            reference=f'IW-{uuid.uuid4().hex[:10].upper()}',
            customer=request.user if request.user.is_authenticated else None,
            customer_name=name,
            customer_email=request.user.email if request.user.is_authenticated else str(payload.get('customer_email', '')).strip(),
            customer_phone=phone,
            delivery_address=address,
            payment_method=payment_method,
            total=total,
        )
        OrderItem.objects.bulk_create([
            OrderItem(
                order=order,
                supermarket=product.supermarket,
                product=product,
                product_name=product.name,
                unit_price=product.price,
                quantity=quantities[str(product.id)],
            )
            for product in product_rows
        ])
    return JsonResponse({
        'reference': order.reference,
        'status': order.status,
        'payment_status': order.payment_status,
        'total': str(order.total),
        'businesses': len({str(product.supermarket_id) for product in product_rows}),
        'message': 'Order received. Payment and business fulfillment are pending confirmation.',
    }, status=201)
