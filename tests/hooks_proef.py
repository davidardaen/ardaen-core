"""Haken voor de tests: de beheerder mag alles, en het versturen wordt genoteerd in plaats van gedaan."""
VERZONDEN = []


def may_read(actor, kind):
    return actor is not None


def may_release(actor, kind):
    return bool(getattr(actor, "is_superuser", False))


def actor_name(actor):
    return f"lid {actor.username}"


def verzend(recipient):
    if recipient.address.startswith("stuk@"):
        raise OSError("verbinding geweigerd")
    VERZONDEN.append((recipient.address, recipient.subject))
    return f"esp-{len(VERZONDEN)}"
