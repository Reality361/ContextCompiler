from .policy import can_view


def invoice_endpoint(actor, invoice):
    if not can_view(actor, invoice):
        raise PermissionError("Invoice ownership is required")
    return {"total": invoice["total"]}
