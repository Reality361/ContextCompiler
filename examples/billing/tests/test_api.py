from billing.api import invoice_endpoint


def test_invoice_endpoint():
    actor = {"id": "sample-owner", "role": "customer"}
    assert invoice_endpoint(actor, {"owner": "sample-owner", "total": 19}) == {"total": 19}
