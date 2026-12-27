"""De haken: wat het pakket aan het platform vraagt, en wat het doet als het platform zwijgt.

Een platform zet CORE_HOOKS op een module met (een deel van) deze functies:

- may_read(actor, kind) -> bool: mag deze actor post van deze soort zien in de uitbox?
- may_release(actor, kind) -> bool: mag deze actor ze écht laten vertrekken?
- actor_name(actor) -> str: de naam voor op het scherm.
- tenant_id_van(obj) -> id | None: de tenant van een object, als de gangbare veldnamen niet volstaan.
- verzend(recipient) -> str | None: verstuur één rij en geef het bericht-id terug; gooi bij een fout.
  Zonder haak verstuurt het pakket met Django's EmailMessage (tekst, en HTML als de rij die heeft).

Faalveilig: zonder haak mag niemand lezen of vrijgeven. Een platform dat de uitbox wil tonen,
zegt zelf wie dat mag; het pakket raadt dat niet.
"""
from django.core.mail import EmailMultiAlternatives

from ardaen_core import conf


def may_read(actor, kind) -> bool:
    eigen = conf.hook("may_read")
    return bool(eigen(actor, kind)) if eigen else False


def may_release(actor, kind) -> bool:
    eigen = conf.hook("may_release")
    return bool(eigen(actor, kind)) if eigen else False


def actor_name(actor) -> str:
    if actor is None:
        return ""
    eigen = conf.hook("actor_name")
    if eigen:
        return eigen(actor) or ""
    for attr in ("display_name", "get_full_name", "name", "username", "email"):
        waarde = getattr(actor, attr, None)
        if callable(waarde):
            waarde = waarde()
        if waarde:
            return str(waarde)
    return str(actor)


def verzend(recipient) -> str | None:
    """Verstuur één rij. De standaardweg; een platform met een eigen verzender (bv. anymail met
    tags en trackingkoppen) zet de haak `verzend`."""
    eigen = conf.hook("verzend")
    if eigen:
        return eigen(recipient)
    bericht = EmailMultiAlternatives(recipient.subject, recipient.body, conf.afzender(), [recipient.address])
    if recipient.html:
        bericht.attach_alternative(recipient.html, "text/html")
    bericht.send()
    return None
