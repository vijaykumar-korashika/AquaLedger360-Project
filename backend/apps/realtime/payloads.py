def _kg(value):
    return format(value, ".2f")


def sales_order(order):
    return {"id": str(order.id), "number": order.order_number, "status": order.status}


def purchase_order(order):
    return {"id": str(order.id), "number": order.po_number, "status": order.status}


def dispatch(item):
    return {"id": str(item.id), "number": item.dispatch_number,
            "order_number": item.order.order_number, "status": item.status}


def payment(item):
    return {"id": str(item.id), "number": item.payment_number, "direction": item.direction,
            "status": item.status, "amount": format(item.amount, ".2f")}


def stock_balance(balance):
    return {"warehouse": str(balance.warehouse_id), "grade_count": balance.grade.count_per_kg,
            "quantity_kg": _kg(balance.quantity_kg), "reserved_kg": _kg(balance.reserved_kg),
            "available_kg": _kg(balance.quantity_kg - balance.reserved_kg)}