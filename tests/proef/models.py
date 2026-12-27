"""Een proefhuurder, een dossier dat bij een huurder hoort, en een nota die zijn tenant erft."""
from django.db import models

from ardaen_core.models import TenantInheritMixin, TenantScopedModel


class Huurder(models.Model):
    name = models.CharField(max_length=80)

    def __str__(self):
        return self.name


class Dossier(TenantScopedModel):
    titel = models.CharField(max_length=80)


class Nota(TenantInheritMixin, TenantScopedModel):
    tenant_parent_field = "dossier"
    dossier = models.ForeignKey(Dossier, on_delete=models.CASCADE)
    tekst = models.CharField(max_length=80, blank=True)
