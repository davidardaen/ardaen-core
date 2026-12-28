"""De haken (wie mag wat, wie verstuurt) en de tenantbasis (erven en bewaken)."""
import pytest
from django.contrib.auth import get_user_model
from django.core import mail as django_mail
from django.core.exceptions import ValidationError

from ardaen_core import conf, hooks
from ardaen_core.apps import controleer_instellingen
from ardaen_core.outbox import may_read, may_release, prepare, release
from tests.proef.models import Dossier, Nota


def _voor(*adressen):
    return [{"address": a, "subject": "O", "body": "T"} for a in adressen]


@pytest.mark.django_db
def test_zonder_haken_mag_niemand_lezen_of_vrijgeven():
    beheerder = get_user_model().objects.create_superuser("baas", "baas@elders.example", "x")
    assert may_read(beheerder, "deelnemers") is False
    assert may_release(beheerder, "deelnemers") is False
    assert hooks.actor_name(beheerder) == "baas"


@pytest.mark.django_db
def test_met_haken_beslist_het_platform(settings):
    settings.CORE_HOOKS = "tests.hooks_proef"
    beheerder = get_user_model().objects.create_superuser("baas", "baas@elders.example", "x")
    lid = get_user_model().objects.create_user("lid", "lid@elders.example", "x")
    assert may_read(lid, "deelnemers") is True
    assert may_release(lid, "deelnemers") is False
    assert may_release(beheerder, "deelnemers") is True
    assert hooks.actor_name(beheerder) == "lid baas"


def test_de_verzendhaak_vervangt_django_mail_en_bewaart_het_esp_id(huurder_a, settings):
    from tests import hooks_proef

    settings.CORE_HOOKS = "tests.hooks_proef"
    settings.CORE_MAIL_ALLOWLIST = ["@elders.example"]
    hooks_proef.VERZONDEN.clear()
    bericht = prepare(tenant=huurder_a, kind="nieuwsbrief", title="Editie 1",
                      recipients=_voor("een@elders.example", "stuk@elders.example"))

    uitslag = release(bericht)

    assert uitslag == {"sent": 1, "refused": 1}
    assert django_mail.outbox == []
    assert hooks_proef.VERZONDEN == [("een@elders.example", "O")]
    assert bericht.recipients.get(address="een@elders.example").esp_id == "esp-1"
    assert "OSError" in bericht.recipients.get(address="stuk@elders.example").reason


def test_een_nota_erft_de_tenant_van_haar_dossier(dossier_a, huurder_a):
    nota = Nota(dossier=dossier_a, tekst="erft")
    nota.save()
    assert nota.tenant_id == huurder_a.pk


def test_een_nota_bij_het_dossier_van_een_andere_tenant_wordt_geweigerd(dossier_a, huurder_b):
    with pytest.raises(ValidationError):
        Nota(tenant=huurder_b, dossier=dossier_a).save()


def test_tenant_id_van_herkent_de_tenant_zelf_en_de_gangbare_velden(huurder_a, dossier_a):
    assert conf.tenant_id_van(huurder_a) == huurder_a.pk
    assert conf.tenant_id_van(dossier_a) == huurder_a.pk
    assert conf.tenant_id_van(None) is None


def test_soorten_kort_valt_terug_op_de_sleutel():
    assert conf.soorten_kort() == {"aanmelden": "Aanmelden", "deelnemers": "Deelnemers", "nieuwsbrief": "nieuwsbrief"}


def test_check_meldt_een_onbekende_dichte_soort_en_lege_soorten(settings):
    settings.CORE_MAIL_DICHT = ["stages", "deelnemers"]
    ids = [f.id for f in controleer_instellingen(None)]
    assert ids == ["ardaen_core.E003"]
    settings.CORE_MAIL_SOORTEN = {}
    settings.CORE_MAIL_DICHT = []
    assert [f.id for f in controleer_instellingen(None)] == ["ardaen_core.E002"]
    settings.ARDAEN_CORE_TENANT_MODEL = ""
    assert "ardaen_core.E001" in [f.id for f in controleer_instellingen(None)]


def test_extra_per_rij_bereikt_de_verzendhaak(huurder_a, settings):
    """Een nieuwsbrief draagt per abonnee een afmeldlink en metadata; dat hoort bij de rij, niet bij het pakket."""
    from tests import hooks_proef

    settings.CORE_HOOKS = "tests.hooks_proef"
    settings.CORE_MAIL_ALLOWLIST = ["@elders.example"]
    gezien = {}
    hooks_proef.VERZONDEN.clear()
    oud = hooks_proef.verzend

    def _onthoud(recipient):
        gezien[recipient.address] = recipient.extra
        return oud(recipient)

    hooks_proef.verzend = _onthoud
    try:
        bericht = prepare(tenant=huurder_a, kind="nieuwsbrief", title="Editie 2", recipients=[
            {"address": "een@elders.example", "subject": "O", "body": "T", "extra": {"metadata": {"abonnee": 1}}},
            {"address": "twee@elders.example", "subject": "O", "body": "T"},
        ])
        release(bericht)
    finally:
        hooks_proef.verzend = oud
    assert gezien == {"een@elders.example": {"metadata": {"abonnee": 1}}, "twee@elders.example": {}}
