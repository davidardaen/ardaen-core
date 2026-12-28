# ardaen-core

De gedeelde ruggengraat van de Ardaen-platformen: tenantbasis, mailpoort en uitbox. Gelift uit de kern van
Parcours (`expo-platform/core`), zonder het tentoonstellingsdomein. Beslissing van David, 27 december 2026
(weg A in `_vault/fotografie/ardaen-platform-structuur-en-roadmap.md`).

Wat erin zit (0.1.0):

- `ardaen_core.models`: `TenantScopedModel` (veld `tenant`, `full_clean()` bij elke bewaring), `SoftDeletable`,
  `TenantInheritMixin` (erft en bewaakt de tenant, veldnaam instelbaar), en de uitbox: `OutgoingMessage` en `Recipient`.
- `ardaen_core.mail`: de mailpoort. `may_send(to, soort)`, `send_gated(...)`, `dry_run(soort)`, `waarom_niet(to, soort)`.
- `ardaen_core.outbox`: `prepare(...)` verstuurt nooit; `release(message)` vraagt de poort per rij en noteert de reden;
  `withdraw(message)`; `na_vrijgave(sleutel)` voor nawerk; `may_read` en `may_release` via de haken.
- `ardaen_core.hooks`: wat het platform zelf beslist (wie mag lezen en vrijgeven, hoe een naam heet, hoe er verstuurd wordt).
- Een systeemcheck die een typefout in de dichte soorten laat falen vóór de uitrol.
- `ardaen_core.validators.validate_merkteken` (0.1.3): een woordmerk of monogram is svg zonder actieve of externe inhoud, of png.

## Installeren in een platform

    pip install -e /srv/ardaen-core          # in de .venv van het platform

settings.py:

    INSTALLED_APPS += ["ardaen_core"]
    ARDAEN_CORE_TENANT_MODEL = "practice.ArtistProfile"   # Parcours: "accounts.Organization"
    ARDAEN_CORE_ACTOR_MODEL = None                         # standaard AUTH_USER_MODEL; Parcours: "accounts.Membership"
    CORE_MAIL_SOORTEN = {"aanmelden": "Aanmeldlinks en wachtwoorden", "offerte": "...", "boeking": "...",
                         "klant": "...", "nieuwsbrief": "...", "ops": "Alarmen van de bewaking"}
    CORE_MAIL_SOORTEN_KORT = {"aanmelden": "Aanmelden", ...}
    CORE_MAIL_LIVE = MAIL_LIVE                             # elk platform houdt zijn eigen omgevingsnamen
    CORE_MAIL_ALLOWLIST = MAIL_ALLOWLIST
    CORE_MAIL_DICHT = []
    CORE_MAIL_NOOIT = []
    CORE_HOOKS = "practice.core_hooks"                     # may_read, may_release, actor_name, verzend, tenant_id_van

Dan `manage.py migrate ardaen_core`. De migratie leest de tenant en de actor uit de instellingen, zoals Django
dat met AUTH_USER_MODEL doet; `makemigrations --check` blijft op elk platform schoon.

## Gebruik

    from ardaen_core.outbox import prepare, release

    bericht = prepare(tenant=profiel, kind="nieuwsbrief", title="Editie 12", context=broadcast, by=request.user,
                      recipients=[{"address": a.email, "name": a.naam, "subject": onderwerp, "body": tekst, "html": html}
                                  for a in abonnees])
    # ... op een scherm: wie mag vrijgeven, duwt
    release(bericht, by=request.user)   # {"sent": n, "refused": m}; elke geweigerde rij heeft een reden

## Tests

    /srv/expo-platform/.venv/bin/python -m pytest -q     # of eender welke venv met Django 5.2 en pytest-django

De tests draaien zonder platform, met een proefhuurder (`tests/proef`). Ze komen uit Parcours (test_uitbox.py,
test_mail_poort.py) en leggen de invariant vast: klaarzetten verstuurt nooit, ook niet met alles open.

## Wat nog niet in dit pakket zit

Berichtsjablonen (`MessageTemplate`, `prepare_from_template`), meldingen (`Notification`), documenten (`Document`),
inkomende mail als taak (`inbound`), rechten per module (`capabilities`), huisstijl als data (`Brand`), ops-check en
scorecard. Volgorde en reden: `ONTWERP.md`.
