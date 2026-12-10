from django import forms
from django.contrib.gis.geos import Point

from damready.dams.models import Dam


class DamForm(forms.ModelForm):
    latitude = forms.FloatField(min_value=-90, max_value=90, help_text="Decimal degrees, e.g. 43.4721")
    longitude = forms.FloatField(min_value=-180, max_value=180, help_text="Decimal degrees, e.g. -89.7314")

    class Meta:
        model = Dam
        fields = [
            "name", "other_names", "nid_id", "state_id", "state", "county", "nearest_city",
            "distance_to_city_mi", "river", "hazard_class", "dam_type", "purposes", "height_ft",
            "length_ft", "max_storage_acft", "normal_storage_acft", "surface_area_acres",
            "drainage_area_sqmi", "spillway_type", "year_completed", "owner_name", "owner_type",
            "operator_name", "directions", "description",
        ]  # fmt: skip
        widgets = {
            "directions": forms.Textarea(attrs={"rows": 4}),
            "description": forms.Textarea(attrs={"rows": 5}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk and self.instance.location:
            self.fields["latitude"].initial = round(self.instance.location.y, 6)
            self.fields["longitude"].initial = round(self.instance.location.x, 6)
        self.order_fields(["name", "latitude", "longitude"])

    def clean_state(self):
        return self.cleaned_data["state"].upper()

    def save(self, commit=True):
        dam = super().save(commit=False)
        dam.location = Point(self.cleaned_data["longitude"], self.cleaned_data["latitude"], srid=4326)
        if commit:
            dam.save()
        return dam
