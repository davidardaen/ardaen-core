"""Merktekens: svg zonder actieve inhoud of png; de rest wordt geweigerd met een reden."""
import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile

from ardaen_core.validators import validate_merkteken

SVG_OK = b'<?xml version="1.0"?><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><path d="M0 0h10v10z" fill="#111"/></svg>'
PNG_OK = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def _bestand(naam, inhoud):
    return SimpleUploadedFile(naam, inhoud)


def test_schone_svg_en_echte_png_mogen():
    validate_merkteken(_bestand("woordmerk.svg", SVG_OK))
    validate_merkteken(_bestand("monogram.PNG", PNG_OK))


@pytest.mark.parametrize("inhoud,stuk", [
    (b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>', "script"),
    (b'<svg xmlns="http://www.w3.org/2000/svg" onload="x()"><path d="M0 0"/></svg>', "gebeurtenissen"),
    (b'<svg xmlns="http://www.w3.org/2000/svg"><foreignObject><div/></foreignObject></svg>', "ingesloten"),
    (b'<svg xmlns="http://www.w3.org/2000/svg"><image href="https://elders.example/x.png"/></svg>', "andere server"),
    (b'<svg xmlns="http://www.w3.org/2000/svg"><use xlink:href="#a"/></svg>', "ingesloten"),
])
def test_gevaarlijke_svg_wordt_geweigerd(inhoud, stuk):
    with pytest.raises(ValidationError) as fout:
        validate_merkteken(_bestand("merk.svg", inhoud))
    assert stuk in str(fout.value)


def test_verkeerde_extensie_of_valse_png():
    with pytest.raises(ValidationError):
        validate_merkteken(_bestand("merk.jpg", PNG_OK))
    with pytest.raises(ValidationError):
        validate_merkteken(_bestand("merk.png", b"GIF89a" + b"\x00" * 16))
    with pytest.raises(ValidationError):
        validate_merkteken(_bestand("merk.svg", b"<html><body>geen svg</body></html>"))


def test_leespositie_blijft_bewaard():
    f = _bestand("woordmerk.svg", SVG_OK)
    f.read(5)
    validate_merkteken(f)
    assert f.tell() == 5


class _Opgeslagen:
    """Nabootsing van een FieldFile dat al in de opslag staat: de inhoud is weg of niet te openen."""
    _committed = True

    def __init__(self, naam):
        self.name = naam

    def read(self, n=-1):
        raise FileNotFoundError(self.name)


def test_opgeslagen_bestand_wordt_niet_herlezen_maar_de_extensie_telt_nog():
    validate_merkteken(_Opgeslagen("practice/merk/woordmerk.svg"))
    with pytest.raises(ValidationError):
        validate_merkteken(_Opgeslagen("practice/merk/woordmerk.gif"))
