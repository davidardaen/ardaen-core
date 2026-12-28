"""Tenantbasis en uitbox.

De tenant heet hier `tenant`, wat hij op het platform ook is (organisatie, fotograaf, kantoor).
De actor is wie iets deed (gebruiker of lidmaatschap, per platform ingesteld). De context is het
ding waar een bericht bij hoort (een editie, een opdracht, een nieuwsbrief) als generieke koppeling,
zodat het pakket geen enkel domeinmodel hoeft te kennen.
"""
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.db import models

from ardaen_core import conf


class TenantScopedModel(models.Model):
    """Abstracte basis voor elke bedrijfstabel: koppelt aan de tenant en valideert bij elke bewaring.

    ``save()`` draait standaard ``full_clean()`` zodat tenant- en integriteitsvalidatie altijd loopt,
    ook via shell, scripts en commando's. ``save(clean=False)`` enkel voor gecontroleerde bulk.
    """

    tenant = models.ForeignKey(
        conf.tenant_model() or "contenttypes.ContentType",  # de check meldt een ontbrekende instelling
        on_delete=models.CASCADE,
        related_name="%(app_label)s_%(class)ss",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True

    def save(self, *args, clean=True, **kwargs):
        if clean:
            self.full_clean()
        super().save(*args, **kwargs)


class SoftDeletable(models.Model):
    """Zachte verwijdering: het record blijft (herstelbaar), de API verbergt het."""

    is_deleted = models.BooleanField(default=False, db_index=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        abstract = True


class TenantInheritMixin:
    """Erft de tenant van een bovenliggend object en bewaakt tenant-consistentie.

    - ``tenant_parent_field``: FK die de tenant bepaalt; hieruit wordt de eigen tenant ingevuld.
    - ``tenant_consistent_fields``: FK-namen waarvan het doel tot dezelfde tenant moet behoren.
    - ``tenant_field``: hoe het tenantveld op dit model heet ("tenant" hier; "organization" in Parcours).
    """

    tenant_parent_field = None
    tenant_consistent_fields = ()
    tenant_field = "tenant"

    def _eigen_tenant_id(self):
        return getattr(self, f"{self.tenant_field}_id", None)

    def _verwachte_tenant_id(self):
        if self.tenant_parent_field:
            ouder = getattr(self, self.tenant_parent_field, None)
            ouder_tenant = conf.tenant_id_van(ouder)
            if ouder_tenant:
                return ouder_tenant
        return self._eigen_tenant_id()

    def clean(self):
        super().clean()
        verwacht = self._verwachte_tenant_id()
        if verwacht and not self._eigen_tenant_id():
            setattr(self, f"{self.tenant_field}_id", verwacht)

        fouten = {}
        eigen = self._eigen_tenant_id()
        if verwacht and eigen and eigen != verwacht:
            fouten[self.tenant_field] = "Komt niet overeen met de tenant van het bovenliggende object."

        toets = eigen or verwacht
        for veld in self.tenant_consistent_fields:
            gerelateerd = getattr(self, veld, None)
            andere = conf.tenant_id_van(gerelateerd)
            if gerelateerd is not None and andere and toets and andere != toets:
                fouten[veld] = "Hoort bij een andere tenant."
        if fouten:
            raise ValidationError(fouten)

    def save(self, *args, clean=True, **kwargs):
        if not self._eigen_tenant_id():
            verwacht = self._verwachte_tenant_id()
            if verwacht:
                setattr(self, f"{self.tenant_field}_id", verwacht)
        super().save(*args, clean=clean, **kwargs)


class OutgoingMessage(TenantScopedModel):
    """Post die klaarstaat om te vertrekken, met per ontvanger een eigen rij.

    De invariant is de regel van David: aanmaken verstuurt nooit. ``outbox.prepare()`` maakt de
    rijen, meer niet; pas ``release()`` doet een poging, en dan nog alleen voor wat de mailpoort
    doorlaat. Zo staat de poort op een scherm in plaats van in een instelling.
    """

    class Status(models.TextChoices):
        READY = "READY", "Klaar om te versturen"
        RELEASED = "RELEASED", "Vrijgegeven"
        WITHDRAWN = "WITHDRAWN", "Ingetrokken"

    kind = models.CharField(max_length=32, help_text="Sleutel uit CORE_MAIL_SOORTEN; bepaalt welke poort geldt.")
    title = models.CharField(max_length=160, help_text="De aanleiding, bv. 'Herinnering inzending'.")
    context_type = models.ForeignKey(ContentType, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    context_id = models.PositiveBigIntegerField(null=True, blank=True)
    context = GenericForeignKey("context_type", "context_id")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.READY)
    created_by = models.ForeignKey(conf.actor_model(), null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    released_by = models.ForeignKey(conf.actor_model(), null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    released_at = models.DateTimeField(null=True, blank=True)
    follow_up = models.CharField(
        max_length=64, blank=True,
        help_text="Sleutel uit outbox.NA_VRIJGAVE: wat er moet gebeuren zodra dit bericht vertrokken is.",
    )

    class Meta:
        ordering = ("-created_at",)
        verbose_name = "uitgaand bericht"
        verbose_name_plural = "uitgaande berichten"
        indexes = [models.Index(fields=["context_type", "context_id"])]

    def __str__(self):
        return f"{self.title} ({self.kind})"

    def clean(self):
        super().clean()
        fouten = {}
        if self.kind not in conf.soorten():
            fouten["kind"] = "Onbekende soort post; kies een sleutel uit CORE_MAIL_SOORTEN."
        if self.context_id and self.context is not None:
            andere = conf.tenant_id_van(self.context)
            if andere and andere != self.tenant_id:
                fouten["context_id"] = "Hoort bij een andere tenant."
        if fouten:
            raise ValidationError(fouten)

    def counts(self):
        """{stand: aantal} over de ontvangers, wat het scherm en de API tonen."""
        from django.db.models import Count

        rijen = self.recipients.values("status").annotate(n=Count("id"))
        return {r["status"]: r["n"] for r in rijen}


class Recipient(TenantScopedModel):
    """Eén ontvanger van één bericht: wat hij krijgt, en wat ermee gebeurd is.

    Onderwerp en tekst staan hier, niet op het bericht: een herinnering noemt per persoon wat er
    ontbreekt, dus 'wat die ontvanger precies kreeg' is de waarheid die je later wil nalezen.
    """

    class Status(models.TextChoices):
        READY = "READY", "Klaar"
        SENT = "SENT", "Verstuurd"
        REFUSED = "REFUSED", "Niet verstuurd"

    message = models.ForeignKey(OutgoingMessage, on_delete=models.CASCADE, related_name="recipients")
    address = models.EmailField()
    name = models.CharField(max_length=160, blank=True)
    subject = models.CharField(max_length=255)
    body = models.TextField()
    html = models.TextField(blank=True, help_text="Optionele HTML-versie; de tekst blijft de waarheid.")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.READY)
    reason = models.CharField(max_length=255, blank=True,
                              help_text="Waarom er niets vertrok: poort dicht, nooit-lijst, onbestelbaar domein, of een fout.")
    esp_id = models.CharField(max_length=255, blank=True, help_text="Het id dat de verzender (ESP) teruggaf, als die er een gaf.")
    extra = models.JSONField(
        default=dict, blank=True,
        help_text="Wat de verzendhaak van het platform nodig heeft bij deze rij: koppen, tags, metadata, trackingkeuze. "
                  "Het pakket leest dit niet.",
    )
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("name", "address")
        verbose_name = "ontvanger"
        verbose_name_plural = "ontvangers"

    def __str__(self):
        return f"{self.name or self.address}: {self.get_status_display()}"

    def clean(self):
        super().clean()
        if self.message_id and self.message.tenant_id != self.tenant_id:
            raise ValidationError({"message": "Hoort bij een andere tenant."})
