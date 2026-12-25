from rest_framework.routers import DefaultRouter
from .views import (GoodsReceiptViewSet, StockBalanceViewSet,
                    StockLedgerViewSet, WarehouseViewSet,StockTransferViewSet,StockAdjustmentViewSet)

router = DefaultRouter()
router.register("warehouses", WarehouseViewSet, basename="warehouse")
router.register("stock", StockBalanceViewSet, basename="stock")
router.register("stock-ledger", StockLedgerViewSet, basename="stock-ledger")
router.register("goods-receipts", GoodsReceiptViewSet, basename="goods-receipt")
router.register("stock-transfers", StockTransferViewSet, basename="stock-transfer")
router.register("stock-adjustments", StockAdjustmentViewSet, basename="stock-adjustment")
urlpatterns = router.urls