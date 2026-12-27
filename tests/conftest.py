import pytest

from tests.proef.models import Dossier, Huurder


@pytest.fixture(autouse=True)
def _dichte_poort(settings):
    """Elke test vertrekt van een dichte poort en de standaardhaken."""
    settings.CORE_MAIL_LIVE = False
    settings.CORE_MAIL_ALLOWLIST = []
    settings.CORE_MAIL_DICHT = []
    settings.CORE_MAIL_NOOIT = []
    settings.CORE_MAIL_ONBESTELBAAR = [".test", ".example", ".invalid", ".localhost", ".local", ".demo"]
    settings.CORE_HOOKS = ""


@pytest.fixture
def huurder_a(db):
    return Huurder.objects.create(name="Huurder A")


@pytest.fixture
def huurder_b(db):
    return Huurder.objects.create(name="Huurder B")


@pytest.fixture
def dossier_a(huurder_a):
    return Dossier.objects.create(tenant=huurder_a, titel="Dossier A")
