from django.db import models


class PostalPlace(models.Model):
    postal_code = models.CharField(max_length=5)
    city = models.CharField(max_length=180)
    city_key = models.CharField(max_length=180)
    state = models.CharField(max_length=2)
    latitude = models.FloatField()
    longitude = models.FloatField()

    class Meta:
        indexes = [
            models.Index(fields=["postal_code"], name="place_postal_code_idx"),
            models.Index(fields=["state", "city_key"], name="place_state_city_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.city}, {self.state} {self.postal_code}"
