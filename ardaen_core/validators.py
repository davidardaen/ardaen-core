"""Validators voor bestanden die een huurder oplaadt en die het platform daarna zelf uitserveert.

Een merkteken (woordmerk, monogram) is vector of png. Een svg is tekst en kan code bevatten; wat
hier binnenkomt, wordt later als <img> en in een manifest getoond, dus: geen script, geen
gebeurtenisattributen, geen ingesloten pagina's en geen verwijzingen naar andere servers.
Overgenomen van Parcours (core/validators.py, validate_brand_logo_file), strakker voor svg.
"""
import re

from django.core.exceptions import ValidationError

MERKTEKEN_EXTENSIES = ("svg", "png")
_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
_SVG_VERBODEN = (b"<script", b"javascript:", b"<foreignobject", b"<iframe", b"<embed", b"<object", b"<use",
                 b"data:text/html", b"<!entity")
_SVG_EXTERN = re.compile(rb"""(?:href|src)\s*=\s*["']\s*(?:https?:)?//""", re.I)
_SVG_GEBEURTENIS = re.compile(rb"\son[a-z]+\s*=", re.I)
_LEESGRENS = 2 * 1024 * 1024  # een merkteken van meer dan 2 MB is geen merkteken


def _kop(file, n=_LEESGRENS) -> bytes:
    """De eerste bytes van een bestand, met de leespositie hersteld."""
    try:
        pos = file.tell()
    except (AttributeError, OSError):
        pos = None
    try:
        file.seek(0)
    except (AttributeError, OSError):
        pass
    data = file.read(n) or b""
    if isinstance(data, str):
        data = data.encode("utf-8", "replace")
    try:
        file.seek(pos or 0)
    except (AttributeError, OSError):
        pass
    return data


def validate_merkteken(file):
    """Een woordmerk of monogram: svg zonder actieve of externe inhoud, of een echte png."""
    naam = (getattr(file, "name", "") or "").lower()
    ext = naam.rsplit(".", 1)[-1] if "." in naam else ""
    if ext not in MERKTEKEN_EXTENSIES:
        raise ValidationError("Een merkteken is een svg of een png.")
    # Een bestand dat al in de opslag staat (FieldFile met _committed) is bij het opladen al
    # gelezen. Het opnieuw openen bij elke full_clean() is zinloos, en als het ondertussen van de
    # schijf verdween, mag dat geen profielopslag doen ontploffen: dan telt enkel de extensie.
    if getattr(file, "_committed", False):
        return
    grootte = getattr(file, "size", None)
    if grootte is not None and grootte > _LEESGRENS:
        raise ValidationError("Het bestand is groter dan 2 MB; een merkteken hoort klein te zijn.")
    kop = _kop(file)
    if ext == "png":
        if not kop.startswith(_PNG_MAGIC):
            raise ValidationError("De inhoud van dit bestand is geen png.")
        return
    laag = kop.lower()
    if b"<svg" not in laag:
        raise ValidationError("Dit bestand is geen svg.")
    if any(sig in laag for sig in _SVG_VERBODEN) or _SVG_GEBEURTENIS.search(laag):
        raise ValidationError("De svg bevat script, gebeurtenissen of ingesloten inhoud en is geweigerd.")
    if _SVG_EXTERN.search(laag):
        raise ValidationError("De svg verwijst naar een andere server en is geweigerd.")
