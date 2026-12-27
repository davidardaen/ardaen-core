"""De uitbox: post staat klaar en vertrekt pas als een mens op versturen duwt. (uit Parcours, test_uitbox.py)

De eerste test is de belangrijkste: ``prepare()`` mag onder geen enkele instelling post laten
vertrekken, ook niet met de poort wagenwijd open. Dat is de afspraak van David als test.
"""
import pytest
from django.core import mail as django_mail
from django.core.exceptions import ValidationError

from ardaen_core.models import OutgoingMessage, Recipient
from ardaen_core.outbox import na_vrijgave, prepare, release, withdraw


def _voor(*adressen):
    return [{"address": a, "name": a.split("@")[0], "subject": "Onderwerp", "body": "Tekst"} for a in adressen]


def _zet_klaar(huurder, **kwargs):
    kwargs.setdefault("kind", "deelnemers")
    kwargs.setdefault("title", "Herinnering inzending")
    kwargs.setdefault("recipients", _voor("een@elders.example"))
    return prepare(tenant=huurder, **kwargs)


def test_klaarzetten_verstuurt_nooit_ook_niet_met_alles_open(huurder_a, settings):
    settings.CORE_MAIL_LIVE = True
    settings.CORE_MAIL_ALLOWLIST = ["@elders.example"]
    settings.CORE_MAIL_ONBESTELBAAR = []

    bericht = _zet_klaar(huurder_a, recipients=_voor("een@elders.example", "twee@elders.example"))

    assert django_mail.outbox == []
    assert bericht.status == OutgoingMessage.Status.READY
    assert bericht.recipients.count() == 2
    assert set(bericht.recipients.values_list("status", flat=True)) == {Recipient.Status.READY}


def test_vrijgeven_laat_door_wat_de_poort_doorlaat(huurder_a, settings):
    settings.CORE_MAIL_ALLOWLIST = ["mag@elders.example"]
    bericht = _zet_klaar(huurder_a, recipients=_voor("mag@elders.example", "magniet@elders.example"))

    uitslag = release(bericht)

    assert uitslag == {"sent": 1, "refused": 1}
    assert [m.to for m in django_mail.outbox] == [["mag@elders.example"]]
    door = bericht.recipients.get(address="mag@elders.example")
    assert door.status == Recipient.Status.SENT and door.sent_at is not None and door.reason == ""
    bericht.refresh_from_db()
    assert bericht.status == OutgoingMessage.Status.RELEASED


@pytest.mark.parametrize(
    "instelling,adres,stuk_van_de_reden",
    [
        ({"CORE_MAIL_NOOIT": ["tom@elders.example"]}, "tom@elders.example", "nooit-lijst"),
        ({"CORE_MAIL_DICHT": ["deelnemers"], "CORE_MAIL_LIVE": True}, "wie@elders.example", "poort staat dicht"),
        ({"CORE_MAIL_LIVE": False}, "wie@elders.example", "testmodus"),
        ({"CORE_MAIL_LIVE": True}, "wie@school.test", "kan niet bestaan"),
    ],
)
def test_elke_weigering_krijgt_een_reden_die_een_mens_begrijpt(huurder_a, settings, instelling, adres, stuk_van_de_reden):
    for sleutel, waarde in instelling.items():
        setattr(settings, sleutel, waarde)
    bericht = _zet_klaar(huurder_a, recipients=_voor(adres))

    release(bericht)

    rij = bericht.recipients.get()
    assert rij.status == Recipient.Status.REFUSED
    assert stuk_van_de_reden in rij.reason
    assert django_mail.outbox == []


def test_tweemaal_vrijgeven_stuurt_niet_tweemaal(huurder_a, settings):
    settings.CORE_MAIL_ALLOWLIST = ["mag@elders.example"]
    bericht = _zet_klaar(huurder_a, recipients=_voor("mag@elders.example"))

    release(bericht)
    tweede = release(bericht)

    assert tweede == {"sent": 0, "refused": 0}
    assert len(django_mail.outbox) == 1


def test_een_mislukte_verzending_blokkeert_de_rest_niet(huurder_a, settings, monkeypatch):
    settings.CORE_MAIL_ALLOWLIST = ["@elders.example"]
    bericht = _zet_klaar(huurder_a, recipients=_voor("stuk@elders.example", "goed@elders.example"))

    echte_send = django_mail.EmailMultiAlternatives.send

    def _soms_stuk(self, *args, **kwargs):
        if self.to == ["stuk@elders.example"]:
            raise OSError("verbinding geweigerd")
        return echte_send(self, *args, **kwargs)

    monkeypatch.setattr(django_mail.EmailMultiAlternatives, "send", _soms_stuk)

    uitslag = release(bericht)

    assert uitslag == {"sent": 1, "refused": 1}
    assert "OSError" in bericht.recipients.get(address="stuk@elders.example").reason
    assert [m.to for m in django_mail.outbox] == [["goed@elders.example"]]


def test_elke_ontvanger_houdt_zijn_eigen_tekst_en_html(huurder_a, settings):
    settings.CORE_MAIL_ALLOWLIST = ["@elders.example"]
    bericht = prepare(
        tenant=huurder_a, kind="deelnemers", title="Herinnering inzending",
        recipients=[
            {"address": "een@elders.example", "name": "Een", "subject": "Voor Een", "body": "Nog: beeld", "html": "<b>beeld</b>"},
            {"address": "twee@elders.example", "name": "Twee", "subject": "Voor Twee", "body": "Nog: tekst"},
        ],
    )

    release(bericht)

    verstuurd = {m.to[0]: m for m in django_mail.outbox}
    assert (verstuurd["een@elders.example"].subject, verstuurd["een@elders.example"].body) == ("Voor Een", "Nog: beeld")
    assert verstuurd["een@elders.example"].alternatives[0] == ("<b>beeld</b>", "text/html")
    assert verstuurd["twee@elders.example"].alternatives == []


def test_leeg_adres_levert_geen_rij_op(huurder_a):
    bericht = prepare(
        tenant=huurder_a, kind="deelnemers", title="Herinnering",
        recipients=[{"address": "", "subject": "O", "body": "T"},
                    {"address": "  ", "subject": "O", "body": "T"},
                    {"address": " echt@elders.example ", "subject": "O", "body": "T"}],
    )
    assert [r.address for r in bericht.recipients.all()] == ["echt@elders.example"]


def test_onbekende_soort_wordt_geweigerd(huurder_a):
    with pytest.raises(ValueError):
        _zet_klaar(huurder_a, kind="verzonnen-soort")
    assert OutgoingMessage.objects.count() == 0


def test_een_bericht_kan_niet_aan_de_context_van_een_andere_tenant_hangen(huurder_b, dossier_a):
    with pytest.raises(ValidationError):
        _zet_klaar(huurder_b, context=dossier_a)


def test_een_bericht_met_context_van_de_eigen_tenant_onthoudt_die(huurder_a, dossier_a):
    bericht = _zet_klaar(huurder_a, context=dossier_a)
    bericht.refresh_from_db()
    assert bericht.context == dossier_a


def test_ontvanger_kan_niet_aan_het_bericht_van_een_andere_tenant_hangen(huurder_a, huurder_b):
    bericht = _zet_klaar(huurder_a)
    rij = Recipient(tenant=huurder_b, message=bericht, address="wie@elders.example", subject="O", body="T")
    with pytest.raises(ValidationError):
        rij.full_clean()


def test_tellingen_vatten_de_standen_samen(huurder_a, settings):
    settings.CORE_MAIL_ALLOWLIST = ["mag@elders.example"]
    bericht = _zet_klaar(huurder_a, recipients=_voor("mag@elders.example", "niet@elders.example"))

    assert bericht.counts() == {Recipient.Status.READY: 2}
    release(bericht)
    assert bericht.counts() == {Recipient.Status.SENT: 1, Recipient.Status.REFUSED: 1}


def test_intrekken_houdt_tegen_wat_nog_klaarstond(huurder_a, settings):
    settings.CORE_MAIL_ALLOWLIST = ["@elders.example"]
    bericht = _zet_klaar(huurder_a, recipients=_voor("een@elders.example", "twee@elders.example"))

    assert withdraw(bericht) == 2
    assert release(bericht) == {"sent": 0, "refused": 0}
    assert django_mail.outbox == []
    bericht.refresh_from_db()
    assert bericht.status == OutgoingMessage.Status.WITHDRAWN
    assert withdraw(bericht) == 0


def test_nawerk_loopt_na_het_vrijgeven_en_kan_het_niet_omverhalen(huurder_a, settings):
    settings.CORE_MAIL_ALLOWLIST = ["@elders.example"]
    gelopen = []

    @na_vrijgave("proef-markeer")
    def _markeer(message):
        gelopen.append(message.pk)
        raise RuntimeError("het nawerk struikelt")

    bericht = _zet_klaar(huurder_a, follow_up="proef-markeer")
    uitslag = release(bericht)

    assert uitslag == {"sent": 1, "refused": 0}
    assert gelopen == [bericht.pk]
    bericht.refresh_from_db()
    assert bericht.status == OutgoingMessage.Status.RELEASED


def test_onbekend_nawerk_wordt_bij_het_klaarzetten_geweigerd(huurder_a):
    with pytest.raises(ValueError):
        _zet_klaar(huurder_a, follow_up="bestaat-niet")
