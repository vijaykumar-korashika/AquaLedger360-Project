from rest_framework.routers import DefaultRouter
from .views import DuesViewSet, PaymentViewSet

router = DefaultRouter()
router.register("payments", PaymentViewSet, basename="payment")
router.register("dues", DuesViewSet, basename="dues")
urlpatterns = router.urls