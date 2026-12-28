# Ontwerpnota ardaen-core

## Waarom

Twee platformen (Parcours voor tentoonstellingen en onderwijs, ardaen-platform voor fotografen) en een derde
(immo) lossen dezelfde problemen op: wie is de tenant, wie mag wat, wat mag de deur uit en wie beslist dat. Parcours
heeft die laag het best gebouwd, ná de lessen van immo, en bijna zonder domeinkennis. Beslissing van David
(27/12/2026): die laag wordt één pakket dat beide platformen gebruiken, met één haak voor de tenant.

## Wat de meting zei

Parcours `core/` telt 6.156 regels. Zonder Python-imports uit expo-apps: models.py, outbox.py, mail.py,
notifications.py, validators.py, middleware.py, storages.py, opslag_s3.py, brand.py. Mét één of twee naden:
inbound.py (Membership, ActionItem, ChecklistItem), capabilities.py (ExpoMembership, WorkGroup),
templates_text.py (expos.stukken, Event), api/tenancy.py (Membership). De echte koppeling zit niet in de
imports maar in de modelvelden: `organization` (accounts.Organization), `expo` (expos.Expo), `created_by`
(accounts.Membership). Die drie zijn in dit pakket vervangen door `tenant` (instelbaar), `context` (generiek)
en `created_by` naar een instelbaar actormodel.

Inhoud in productie op 27/12: OutgoingMessage 5, Recipient 9, Notification 885, Document 7, InboundMail 0,
Brand 2, MessageTemplate 10. Een overstap van Parcours naar het pakket is dus een kleine datamigratie.

## Beslissingen

1. **Veldnaam `tenant`**, niet `organization`. Parcours houdt zijn eigen `core.TenantScopedModel` met `organization`
   voor zijn 170 domeinmodellen; alleen wat het pakket zelf bezit (uitbox, straks meldingen en documenten) verhuist.
   `TenantInheritMixin.tenant_field` maakt de mixin bruikbaar op beide namen.
2. **Tenant en actor uit de instellingen**, als bij AUTH_USER_MODEL. De migratie is met de hand platformvrij gemaakt
   (`to=conf.tenant_model()`, `swappable_dependency`). Op elk platform blijft `makemigrations --check` schoon.
3. **Context generiek** (ContentType + id) in plaats van een FK naar een editie. Een bericht hoort bij een expo, een
   opdracht, een nieuwsbrief of niets; de tenantbewaking kijkt via `conf.tenant_id_van()` (haak, dan gangbare
   veldnamen `tenant_id`, `organization_id`, `practitioner_id`, `profile_id`, dan het object zelf).
4. **Soorten post per platform** (`CORE_MAIL_SOORTEN`), want de soorten van Parcours (stage, expo-tickets) bestaan
   niet bij een fotograaf. De check E003 vangt een typefout in de dichte lijst, zoals core.E001 in Parcours.
5. **Haken in plaats van importen.** Wie mag lezen en vrijgeven, hoe een actor heet, hoe er verstuurd wordt: het
   platform zegt het in `CORE_HOOKS`. Zonder haak mag niemand lezen of vrijgeven (faalveilig), en verstuurt het
   pakket met Django's eigen mail. ardaen zet de haak `verzend` op zijn anymail-pad met tags en trackingkoppen.
6. **Canonieke instellingsnamen** (`CORE_MAIL_*`); elk platform zet ze in settings.py vanuit zijn eigen omgevingsnamen
   (`EXPO_EMAIL_*`, `MAIL_LIVE`). Geen stille terugval op oude namen: een typefout mag geen poort openzetten.
7. **`html` en `esp_id` op de ontvanger**: ardaen stuurt HTML en krijgt een bericht-id van Mailjet terug; de tekst
   blijft de waarheid die je naleest.

## Fasen

- **0.1.0 tot 0.1.2 (dit):** tenantbasis, mailpoort, uitbox, haken, check; `extra` per rij (0.1.1);
  `CORE_MAIL_PREFIX` (0.1.2); 38 tests.
- **0.2:** `Notification` + `notify()`, `Document` met privé-opslag en validators, `MessageTemplate` met
  `prepare_from_template` (de editiecontext wordt een haak `basiscontext(context)`).
- **0.3:** `inbound` (mail wordt melding én taak; de taak via een haak), `capabilities` (rechten per module boven de
  rol; het lidmaatschap via een haak), ops-check met grenzen.
- **Adoptie ardaen (eerst):** installeren, instellen, migreren; haken in `practice/core_hooks.py` (eigenaar mag
  vrijgeven, verzenden via mailing.service); eerste gebruiker: de nieuwsbrief (Broadcast wordt een
  OutgoingMessage met per abonnee een rij) en klantmail (offerte, boeking); scherm "Uitbox" in de studio
  (lijst, ontvangers, vrijgeven, intrekken), overgenomen van `expo-platform/core/api/outbox.py`.
- **Adoptie Parcours, stap a (28/12, klaar):** de mailpoort. `core/mail.py` is een doorgeefluik naar
  `ardaen_core.mail`; de soorten staan in `core/soorten.py`; `CORE_MAIL_PREFIX = "EXPO_EMAIL"` laat de poort de
  bestaande knoppen lezen, zodat de 25 verzenders en de tests ongewijzigd blijven. Het pakket staat NIET in
  INSTALLED_APPS van Parcours: zijn uitbox blijft de eigen `core.OutgoingMessage` (twee FK's uit `expos` wijzen
  ernaar), en een tweede uitboxtabel zou verwarren.
- **Adoptie Parcours, stap b (later, met een rustig moment voor Fragments 2027):** `core.outbox`/`core.mail` worden dunne doorgeefluiken naar het pakket;
  datamigratie van `core_outgoingmessage` en `core_recipient` (5 en 9 rijen) én van de twee FK's in `expos`
  (`outgoing_message` op twee modellen); de uitbox-API blijft, haken in `core/hooks.py` met de bestaande
  `MODULE_BY_KIND` en `capabilities`; `core.outbox` wordt een doorgeefluik zoals `core.mail` nu.
- **Later (weg C):** ardaen op `accounts.Organization` met Membership, zodra een huurder met een team of een
  abonnement komt. Dan worden abonnementen, facturen en webhooks uit Parcours letterlijk bruikbaar.

## Wat bewust in Parcours blijft

csv_io.py (891 regels, tien imports), scorecard.py en ops.py (overlappen met wachtpost), huisstijl/ (de
letters en kaders van Fragments), api/csv_views.py en lijst_pdf.py.

## Werkwijze

Eén taak, één tak, één worktree, zoals overal onder /srv. Een nieuwe versie van het pakket is een tag op main;
de platformen wijzen met `pip install -e` naar de werkkopie, zodat een wijziging eerst in hun eigen tests
breekt vóór ze uitgerold wordt.
