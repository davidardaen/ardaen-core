from django.apps import AppConfig
from django.core.checks import Error, register


class ArdaenCoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "ardaen_core"
    verbose_name = "Ardaen core (tenantbasis, mailpoort, uitbox)"

    def ready(self):
        register(controleer_instellingen)


def controleer_instellingen(app_configs, **kwargs):
    """Wat een platform móét instellen, en de ene typefout die stil post zou laten vertrekken.

    'stages' of 'Stage' is geen soort, dus `dicht()` zegt nee en de post vertrekt. Daarom laat een
    onbekende naam in CORE_MAIL_DICHT `manage.py check` falen; een uitrol draait die check vóór de
    herstart.
    """
    from django.conf import settings

    from ardaen_core import conf

    fouten = []
    if not getattr(settings, "ARDAEN_CORE_TENANT_MODEL", ""):
        fouten.append(Error(
            "ARDAEN_CORE_TENANT_MODEL ontbreekt.",
            hint="Zet in settings.py het model dat de tenant is, bv. 'accounts.Organization' of 'practice.ArtistProfile'.",
            id="ardaen_core.E001",
        ))
    soorten = conf.soorten()
    if not soorten:
        fouten.append(Error(
            "CORE_MAIL_SOORTEN is leeg.",
            hint="Elke verzender zegt wat voor post het is; zonder soorten kan de poort niets open- of dichtzetten.",
            id="ardaen_core.E002",
        ))
    onbekend = sorted({(s or "").strip() for s in conf.dicht_lijst()} - set(soorten) - {""})
    if onbekend:
        fouten.append(Error(
            "CORE_MAIL_DICHT bevat een onbekende soort post: " + ", ".join(onbekend),
            hint="Kies uit: " + ", ".join(sorted(soorten)) + ". Een onbekende naam houdt niets tegen, "
                 "dus de poort zou voor die soort opengaan.",
            id="ardaen_core.E003",
        ))
    return fouten
