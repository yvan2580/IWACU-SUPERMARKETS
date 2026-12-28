from django.urls import include, path
from rest_framework.routers import DefaultRouter

from api.views import (
    RegisterAPIView, LoginAPIView, LogoutAPIView, MeAPIView,
    ProductCategoryViewSet, BrandViewSet, ProductViewSet,
    BranchListingViewSet, CartAPIView, CartItemAPIView,
    CheckoutAPIView, MyAddressViewSet, SupermarketBranchViewSet,
)
from api import resource_urls

router = DefaultRouter()
router.register("categories", ProductCategoryViewSet, basename="category")
router.register("brands", BrandViewSet, basename="brand")
router.register("products", ProductViewSet, basename="product")
router.register("listings", BranchListingViewSet, basename="listing")
router.register("addresses", MyAddressViewSet, basename="address")
router.register("business/branches", SupermarketBranchViewSet, basename="business-branch")

urlpatterns = [
    path("auth/register/", RegisterAPIView.as_view(), name="api-register"),
    path("auth/login/", LoginAPIView.as_view(), name="api-login"),
    path("auth/logout/", LogoutAPIView.as_view(), name="api-logout"),
    path("auth/me/", MeAPIView.as_view(), name="api-me"),
    path("cart/", CartAPIView.as_view(), name="api-cart"),
    path("cart/items/<uuid:item_id>/", CartItemAPIView.as_view(), name="api-cart-item"),
    path("checkout/", CheckoutAPIView.as_view(), name="api-checkout"),
    path("", include(router.urls)),
    path("", include(resource_urls.urlpatterns)),
]
