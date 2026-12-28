"""De uitbox: post komt eerst klaar te staan en vertrekt nooit vanzelf.

Dit is de werkwijze van David als code in plaats van als afspraak. Twee functies, en het verschil
tussen de twee ís de regel:

- ``prepare()`` maakt een bericht met per ontvanger een rij. Het verstuurt niets, ooit.
- ``release()`` doet een poging per rij, vraagt de mailpoort om toestemming, en schrijft bij elke
  rij op wat er gebeurd is, ook als er niets vertrok, en dan met de reden erbij.

Overgenomen uit Parcours (core/outbox.py). Verschillen: de tenant heet `tenant`, de context is
generiek (een editie, een opdracht, een nieuwsbrief), wie mag lezen en vrijgeven zegt het platform
via de haken, en het versturen zelf kan het platform overnemen (haak `verzend`).
"""
import logging

from django.utils import timezone

from ardaen_core import conf, hooks
from ardaen_core.mail import may_send, waarom_niet
from ardaen_core.models import OutgoingMessage, Recipient

log = logging.getLogger("ardaen_core.outbox")

# Wat er ná het vrijgeven moet gebeuren, per soort post die daarom vraagt. Een producent
# registreert hier wat hij daarna wil doen; het bericht bewaart enkel de sleutel, nooit een pad
# naar code: gegevens horen geen code aan te wijzen.
NA_VRIJGAVE = {}


def na_vrijgave(sleutel):
    """Registreer wat er na het vrijgeven van een bericht met deze sleutel moet gebeuren."""

    def _registreer(functie):
        NA_VRIJGAVE[sleutel] = functie
        return functie

    return _registreer


may_read = hooks.may_read
may_release = hooks.may_release


def prepare(*, tenant, kind, title, recipients, context=None, by=None, follow_up=""):
    """Zet post klaar. Verstuurt niets.

    ``recipients`` is een lijst van dicts met ``address``, ``subject``, ``body`` en optioneel
    ``name``, ``html`` en ``extra`` (wat de verzendhaak van het platform bij deze rij nodig heeft). Elke ontvanger krijgt zijn eigen tekst. Een adres dat twee keer in de
    lijst staat, krijgt twee rijen: stilzwijgend samenvoegen zou verbergen dat iemand dubbel in een
    lijst zit.
    """
    if kind not in conf.soorten():
        raise ValueError(f"onbekende soort post: {kind!r}")
    if follow_up and follow_up not in NA_VRIJGAVE:
        raise ValueError(f"onbekend nawerk: {follow_up!r}")

    message = OutgoingMessage(tenant=tenant, kind=kind, title=title, created_by=by, follow_up=follow_up)
    if context is not None:
        message.context = context
    message.save()
    rows = [
        Recipient(
            tenant=tenant, message=message,
            address=(r["address"] or "").strip(), name=r.get("name", ""),
            subject=r["subject"], body=r["body"], html=r.get("html", "") or "",
            extra=dict(r.get("extra") or {}),
        )
        for r in recipients
        if (r.get("address") or "").strip()
    ]
    for row in rows:
        row.full_clean()
    Recipient.objects.bulk_create(rows)
    log.info("uitbox: %s rij(en) klaargezet voor '%s' (soort %s)", len(rows), title, kind)
    return message


def release(message, *, by=None):
    """Doe een poging voor elke rij die nog klaarstaat, en noteer per rij wat er gebeurde.

    Geeft {sent, refused} terug. Een rij die al verstuurd is, wordt niet opnieuw geprobeerd:
    tweemaal dezelfde mail is erger dan geen mail.
    """
    if message.status == OutgoingMessage.Status.WITHDRAWN:
        log.info("uitbox: '%s' is ingetrokken; niets vrijgegeven", message.title)
        return {"sent": 0, "refused": 0}
    sent = refused = 0
    for row in message.recipients.filter(status=Recipient.Status.READY):
        if not may_send(row.address, soort=message.kind):
            row.status = Recipient.Status.REFUSED
            row.reason = waarom_niet(row.address, message.kind)
            refused += 1
        else:
            try:
                row.esp_id = hooks.verzend(row) or ""
                row.status = Recipient.Status.SENT
                row.sent_at = timezone.now()
                sent += 1
            except Exception as fout:  # noqa: BLE001 - de reden hoort op het scherm, niet in een 500
                log.exception("uitbox: versturen mislukt naar %s", row.address)
                row.status = Recipient.Status.REFUSED
                row.reason = f"Versturen mislukte: {fout.__class__.__name__}"
                refused += 1
        row.save(update_fields=["status", "reason", "esp_id", "sent_at", "updated_at"])

    message.status = OutgoingMessage.Status.RELEASED
    message.released_by = by
    message.released_at = timezone.now()
    message.save(update_fields=["status", "released_by", "released_at", "updated_at"])

    # Het nawerk mag het vrijgeven niet omverhalen: de post is weg, dat staat vast.
    taak = NA_VRIJGAVE.get(message.follow_up) if message.follow_up else None
    if message.follow_up and taak is None:
        log.error("uitbox: nawerk '%s' van bericht %s is niet geregistreerd", message.follow_up, message.pk)
    if taak is not None:
        try:
            taak(message)
        except Exception:  # noqa: BLE001
            log.exception("uitbox: nawerk '%s' mislukte voor bericht %s", message.follow_up, message.pk)

    log.info("uitbox: '%s': %s verstuurd, %s geweigerd", message.title, sent, refused)
    return {"sent": sent, "refused": refused}


def withdraw(message, *, by=None):
    """Trek klaarstaande post in. Wat al vertrok, blijft vertrokken; de rest krijgt een reden."""
    if message.status != OutgoingMessage.Status.READY:
        return 0
    n = message.recipients.filter(status=Recipient.Status.READY).update(
        status=Recipient.Status.REFUSED, reason="Ingetrokken vóór het vertrok.", updated_at=timezone.now(),
    )
    message.status = OutgoingMessage.Status.WITHDRAWN
    message.released_by = by
    message.save(update_fields=["status", "released_by", "updated_at"])
    return n
