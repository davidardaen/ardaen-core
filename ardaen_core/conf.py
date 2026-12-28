"""Instellingen van het pakket, gelezen op het moment van gebruik.

Niets wordt bij het laden vastgezet: tests wisselen instellingen per test, en een platform mag
zijn eigen omgevingsnamen houden en ze in settings.py op deze canonieke namen zetten.

Verplicht per platform:
- ARDAEN_CORE_TENANT_MODEL: het model dat de tenant is ("accounts.Organization", "practice.ArtistProfile").
- CORE_MAIL_SOORTEN: dict van soortsleutel naar omschrijving; de poort werkt per soort.

Optioneel:
- ARDAEN_CORE_ACTOR_MODEL: wie iets deed (standaard AUTH_USER_MODEL; Parcours: "accounts.Membership").
- CORE_MAIL_SOORTEN_KORT: dezelfde sleutels in één of twee woorden, voor een kolom.
- CORE_MAIL_LIVE, CORE_MAIL_ALLOWLIST, CORE_MAIL_DICHT, CORE_MAIL_NOOIT, CORE_MAIL_ONBESTELBAAR: de poort.
- CORE_MAIL_PREFIX: een platform dat zijn knoppen al anders noemt (Parcours: EXPO_EMAIL_LIVE, ...) zet hier
  dat voorvoegsel; de poort leest dan die namen, ook als tests ze per test wisselen. Standaard "CORE_MAIL".
- CORE_HOOKS: pad naar een module met de haken (zie hooks.py).
"""
from functools import lru_cache
from importlib import import_module

from django.conf import settings

ONBESTELBAAR_STANDAARD = (".test", ".example", ".invalid", ".localhost", ".local", ".demo")


def tenant_model() -> str:
    return getattr(settings, "ARDAEN_CORE_TENANT_MODEL", "")


def actor_model() -> str:
    return getattr(settings, "ARDAEN_CORE_ACTOR_MODEL", "") or settings.AUTH_USER_MODEL


def _knop(naam: str, standaard):
    """Een knop van de poort onder het voorvoegsel van het platform (CORE_MAIL_PREFIX, standaard CORE_MAIL)."""
    prefix = getattr(settings, "CORE_MAIL_PREFIX", "CORE_MAIL") or "CORE_MAIL"
    return getattr(settings, f"{prefix}_{naam}", standaard)


def soorten() -> dict:
    waarde = getattr(settings, "CORE_MAIL_SOORTEN", None)
    if waarde is None:
        waarde = _knop("SOORTEN", {})
    return dict(waarde or {})


def soorten_kort() -> dict:
    waarde = getattr(settings, "CORE_MAIL_SOORTEN_KORT", None)
    if waarde is None:
        waarde = _knop("SOORTEN_KORT", {})
    kort = dict(waarde or {})
    return {k: kort.get(k, k) for k in soorten()}


def live() -> bool:
    return bool(_knop("LIVE", False))


def allowlist() -> list:
    return list(_knop("ALLOWLIST", []) or [])


def dicht_lijst() -> list:
    return list(_knop("DICHT", []) or [])


def nooit_lijst() -> list:
    return list(_knop("NOOIT", []) or [])


def onbestelbaar_lijst() -> list:
    waarde = _knop("ONBESTELBAAR", None)
    return list(ONBESTELBAAR_STANDAARD) if waarde is None else list(waarde)


def afzender() -> str:
    return getattr(settings, "DEFAULT_FROM_EMAIL", "") or "webmaster@localhost"


@lru_cache(maxsize=8)
def _laad_hooks(pad: str):
    return import_module(pad) if pad else None


def hook(naam: str):
    """De haak met deze naam uit CORE_HOOKS, of None als het platform ze niet invult."""
    pad = getattr(settings, "CORE_HOOKS", "") or ""
    module = _laad_hooks(pad)
    return getattr(module, naam, None) if module else None


def tenant_id_van(obj):
    """De tenant van een willekeurig object, voor de bewaking dat alles bij één tenant hoort.

    Eerst de haak `tenant_id_van`, dan de gangbare veldnamen, dan: is het object zelf de tenant?
    """
    if obj is None:
        return None
    eigen = hook("tenant_id_van")
    if eigen is not None:
        uitkomst = eigen(obj)
        if uitkomst is not None:
            return uitkomst
    for veld in ("tenant_id", "organization_id", "practitioner_id", "profile_id"):
        waarde = getattr(obj, veld, None)
        if waarde:
            return waarde
    label = f"{obj._meta.app_label}.{obj._meta.object_name}" if hasattr(obj, "_meta") else ""
    if label and label == tenant_model():
        return obj.pk
    return None
