from rest_framework.routers import DefaultRouter
from .views import DispatchViewSet, VehicleViewSet

router = DefaultRouter()
router.register("vehicles", VehicleViewSet, basename="vehicle")
router.register("dispatches", DispatchViewSet, basename="dispatch")
urlpatterns = router.urls