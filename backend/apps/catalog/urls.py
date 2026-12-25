from rest_framework.routers import DefaultRouter
from .views import ShrimpGradeViewSet, DailyRateViewSet

router = DefaultRouter()
router.register("grades", ShrimpGradeViewSet, basename="grade")
router.register("rates", DailyRateViewSet, basename="rate")
urlpatterns = router.urls