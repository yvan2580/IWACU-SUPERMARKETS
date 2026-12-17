"""
URL configuration for IWACU_SUPERMARKETS project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path
from supermarkets import api

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/auth/csrf/', api.csrf_token, name='api-csrf'),
    path('api/auth/register/', api.register, name='api-register'),
    path('api/auth/login/', api.sign_in, name='api-login'),
    path('api/auth/me/', api.current_user, name='api-current-user'),
    path('api/auth/logout/', api.sign_out, name='api-logout'),
    path('api/businesses/', api.businesses, name='api-businesses'),
    path('api/businesses/<slug:slug>/', api.business_detail, name='api-business-detail'),
    path('api/products/', api.products, name='api-products'),
    path('api/requests/', api.create_product_request, name='api-create-product-request'),
    path('api/orders/', api.create_order, name='api-create-order'),
]
