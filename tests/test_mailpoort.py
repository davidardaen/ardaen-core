"""De mailpoort: naar wie vertrekt er echt post, en van welke soort? (uit Parcours, test_mail_poort.py)"""
import pytest

from ardaen_core.mail import allowlisted, dry_run, may_send, send_gated, waarom_niet


def test_exact_adres_op_de_allowlist_mag_door(settings):
    settings.CORE_MAIL_ALLOWLIST = ["docent@school.test"]
    assert may_send("docent@school.test")
    assert may_send("Docent@School.Test")
    assert may_send("  docent@school.test  ")
    assert not may_send("iemand.anders@school.test")


def test_domeinregel_dekt_een_hele_klas_maar_geen_subdomein(settings):
    settings.CORE_MAIL_ALLOWLIST = ["@student.school.test"]
    assert may_send("nieuwe.student@student.school.test")
    assert not may_send("iemand@school.test")
    assert not may_send("iemand@kwaad-student.school.test")


def test_live_opent_een_soort_die_niet_dicht_staat(settings):
    settings.CORE_MAIL_LIVE = True
    settings.CORE_MAIL_ONBESTELBAAR = []
    assert may_send("wie.dan.ook@elders.test", soort="aanmelden")


def test_zonder_soort_geldt_enkel_de_allowlist_ook_als_live_open_staat(settings):
    settings.CORE_MAIL_LIVE = True
    settings.CORE_MAIL_ONBESTELBAAR = []
    assert not may_send("wie.dan.ook@elders.test")


def test_dichte_soort_blijft_hangen_ook_als_live_open_staat(settings):
    settings.CORE_MAIL_LIVE = True
    settings.CORE_MAIL_ONBESTELBAAR = []
    settings.CORE_MAIL_DICHT = ["deelnemers"]
    assert not may_send("wie@elders.test", soort="deelnemers")
    assert may_send("wie@elders.test", soort="aanmelden")
    assert dry_run("deelnemers") and not dry_run("aanmelden")


def test_dicht_wint_van_de_allowlist(settings):
    settings.CORE_MAIL_ALLOWLIST = ["wie@elders.test"]
    settings.CORE_MAIL_DICHT = ["deelnemers"]
    assert not may_send("wie@elders.test", soort="deelnemers")


def test_nooit_wint_van_alles(settings):
    settings.CORE_MAIL_LIVE = True
    settings.CORE_MAIL_ONBESTELBAAR = []
    settings.CORE_MAIL_ALLOWLIST = ["tom@elders.test"]
    settings.CORE_MAIL_NOOIT = ["tom@elders.test", "@weg.test"]
    assert not may_send("tom@elders.test", soort="aanmelden")
    assert not may_send("iemand@weg.test", soort="aanmelden")
    assert "nooit-lijst" in waarom_niet("tom@elders.test", "aanmelden")


def test_onbestelbaar_domein_blijft_dicht_op_de_live_knop_maar_niet_op_de_allowlist(settings):
    settings.CORE_MAIL_LIVE = True
    assert not may_send("iemand@school.test", soort="aanmelden")
    assert "kan niet bestaan" in waarom_niet("iemand@school.test", "aanmelden")
    settings.CORE_MAIL_ALLOWLIST = ["@school.test"]
    assert may_send("iemand@school.test", soort="aanmelden")


def test_wat_geen_adres_is_gaat_nooit_door(settings):
    settings.CORE_MAIL_ALLOWLIST = ["@school.test"]
    assert not may_send("")
    assert not may_send(None)
    assert not allowlisted("zonder-apenstaartje")


@pytest.mark.django_db
def test_send_gated_verstuurt_enkel_wat_de_poort_doorlaat(settings, mailoutbox):
    settings.CORE_MAIL_ALLOWLIST = ["@school.test"]
    assert send_gated("mag@school.test", "Onderwerp", "Tekst", html="<p>Tekst</p>") is True
    assert send_gated("mag.niet@elders.test", "Onderwerp", "Tekst") is False
    assert [m.to for m in mailoutbox] == [["mag@school.test"]]
    assert mailoutbox[0].alternatives[0][1] == "text/html"


def test_een_platform_met_eigen_knopnamen_zet_het_voorvoegsel(settings):
    """Parcours heet zijn knoppen EXPO_EMAIL_*; de poort leest die dan, ook als een test ze wisselt."""
    settings.CORE_MAIL_PREFIX = "EXPO_EMAIL"
    settings.EXPO_EMAIL_LIVE = True
    settings.EXPO_EMAIL_ALLOWLIST = []
    settings.EXPO_EMAIL_DICHT = ["deelnemers"]
    settings.EXPO_EMAIL_NOOIT = ["tom@elders.test"]
    settings.EXPO_EMAIL_ONBESTELBAAR = []
    settings.CORE_MAIL_LIVE = False  # de canonieke naam telt niet meer zodra het voorvoegsel gezet is
    assert may_send("wie@elders.test", soort="aanmelden")
    assert not may_send("wie@elders.test", soort="deelnemers")
    assert not may_send("tom@elders.test", soort="aanmelden")
    assert dry_run("deelnemers") and not dry_run("aanmelden")
