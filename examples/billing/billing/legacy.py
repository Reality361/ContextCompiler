def invoice_endpoint(actor, invoice):
    """Legacy export used in migration fixtures."""
    return {"total": invoice["legacy_total"]}
