"""Eén mailpoort voor een platform: dry-run tenzij de poort voor deze soort post open staat.

``may_send`` is dé poort: elke verzender vraagt het hier, niemand herhaalt de regel zelf.

Twee knoppen, die samenwerken:

* **CORE_MAIL_ALLOWLIST**: adressen of hele domeinen die altijd post mogen krijgen. Een regel die
  met '@' begint dekt een heel domein (bv. '@student.luca-arts.be'). Subdomeinen tellen niet mee.
* **CORE_MAIL_LIVE + CORE_MAIL_DICHT**: met LIVE open vertrekt post naar iedereen, behalve de soorten
  die op DICHT staan. Zo kan 'alles mag de deur uit, behalve stage' bestaan zonder dat elk adres
  apart op de allowlist moet.
* **CORE_MAIL_NOOIT**: adressen of domeinen die langs geen enkel pad nog post krijgen. Wint van alles.

Drie regels houden de tweede knop veilig:

1. Dicht wint van de allowlist.
2. Een verzender zonder soort houdt de strakke regel: alleen de allowlist.
3. Nooit naar een onbestelbaar domein (CORE_MAIL_ONBESTELBAAR: .test, .example, .demo, ...); die
   rem geldt op de LIVE-knop, niet op een adres dat je zelf op de allowlist zette.

Overgenomen uit Parcours (core/mail.py); de instellingen heten hier CORE_MAIL_* en de soorten komen
uit CORE_MAIL_SOORTEN, want elk platform heeft zijn eigen soorten post.
"""
import logging

from django.core.mail import EmailMultiAlternatives

from ardaen_core import conf

log = logging.getLogger("ardaen_core.mail")


def soorten() -> dict:
    """Sleutel naar omschrijving, zoals het platform ze instelde."""
    return conf.soorten()


def _staat_op(to, regels):
    """Komt dit adres (of zijn domein) voor in deze lijst? Een regel met '@' dekt het hele domein."""
    to = (to or "").strip().lower()
    if "@" not in to:
        return False
    domein = "@" + to.split("@", 1)[1]
    for regel in regels:
        regel = (regel or "").strip().lower()
        if not regel:
            continue
        if regel == (domein if regel.startswith("@") else to):
            return True
    return False


def allowlisted(to):
    return _staat_op(to, conf.allowlist())


def nooit(to):
    return _staat_op(to, conf.nooit_lijst())


def dicht(soort):
    if not soort:
        return False
    return soort in {(s or "").strip() for s in conf.dicht_lijst()}


def onbestelbaar(to):
    """Een domein dat nooit bestaat (voorbeeld- of demodomein): niet proberen, dat bouncet."""
    to = (to or "").strip().lower()
    if "@" not in to:
        return False
    domein = to.rsplit("@", 1)[1]
    return any(domein == achter.lstrip(".") or domein.endswith(achter) for achter in conf.onbestelbaar_lijst())


def may_send(to, soort=None):
    """De mailpoort: mag er naar dit adres écht verstuurd worden, of blijft het dry-run?"""
    if not to:
        return False
    if nooit(to):
        log.warning("niet verstuurd: %s staat op CORE_MAIL_NOOIT (soort '%s')", to, soort)
        return False
    if dicht(soort):
        log.info("poort dicht voor soort '%s': post naar %s blijft dry-run", soort, to)
        return False
    if allowlisted(to):
        return True
    if soort is None:
        return False
    if not conf.live():
        return False
    if onbestelbaar(to):
        log.warning("niet verstuurd: %s heeft een onbestelbaar domein (soort '%s')", to, soort)
        return False
    return True


def dry_run(soort=None):
    """Blijft post van deze soort hangen? Voor de 'dry_run'-vlag in schermen; zegt niets over de allowlist."""
    return dicht(soort) or not conf.live()


def waarom_niet(to, soort):
    """De reden die een mens begrijpt, in dezelfde volgorde als ``may_send`` ze toepast."""
    if nooit(to):
        return "Dit adres staat op de nooit-lijst."
    if dicht(soort):
        return f"De poort staat dicht voor '{conf.soorten().get(soort, soort)}'."
    if not conf.live():
        return "Het platform staat in testmodus; alleen adressen op de allowlist krijgen post."
    if onbestelbaar(to):
        return "Het domein van dit adres kan niet bestaan."
    return "De mailpoort liet dit adres niet door."


def send_gated(to, subject, text, html=None, soort=None):
    """Verstuur meteen, als de poort het toelaat. Voor transactionele post die geen uitbox vraagt."""
    if not to:
        return False
    if not may_send(to, soort=soort):
        log.info("DRY-RUN mail naar %s (niet verstuurd): %s", to, subject)
        return False
    try:
        msg = EmailMultiAlternatives(subject, text, conf.afzender(), [to])
        if html:
            msg.attach_alternative(html, "text/html")
        msg.track_clicks = False
        msg.track_opens = False
        msg.send()
        return True
    except Exception:  # noqa: BLE001 - de aanroeper mag niet crashen op een mailfout
        log.exception("Mail versturen mislukt naar %s (%s)", to, subject)
        return False
