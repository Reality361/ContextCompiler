from .roles import is_support


def can_view(actor, invoice):
    return actor["id"] == invoice["owner"] or is_support(actor)
