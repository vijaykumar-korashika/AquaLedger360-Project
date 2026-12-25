from rest_framework.exceptions import APIException


class BusinessRuleError(APIException):
    """Raised by services when a business rule is violated. Returns HTTP 400."""
    status_code = 400
    default_code = "business_rule_violation"
    default_detail = "This action is not allowed."

    