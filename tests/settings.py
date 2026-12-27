"""Testinstellingen: een kale Django met een proefhuurder, zodat het pakket zonder platform draait."""
SECRET_KEY = "proef"
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "ardaen_core",
    "tests.proef",
]
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
DEFAULT_FROM_EMAIL = "post@proef.example"

ARDAEN_CORE_TENANT_MODEL = "proef.Huurder"
CORE_MAIL_SOORTEN = {
    "aanmelden": "Aanmeldlinks en uitnodigingen voor een account",
    "deelnemers": "Deelnemers: uitnodiging en herinnering",
    "nieuwsbrief": "Nieuwsbrief naar de abonnees",
}
CORE_MAIL_SOORTEN_KORT = {"aanmelden": "Aanmelden", "deelnemers": "Deelnemers"}
CORE_MAIL_LIVE = False
CORE_MAIL_ALLOWLIST = []
CORE_MAIL_DICHT = []
CORE_MAIL_NOOIT = []
CORE_HOOKS = ""
