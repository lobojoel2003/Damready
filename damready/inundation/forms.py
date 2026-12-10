from pathlib import Path

from django import forms
from django.conf import settings

from damready.inundation.importer import UPLOAD_SUFFIXES
from damready.inundation.models import AtRiskFeature, InundationMap


class InundationUploadForm(forms.ModelForm):
    upload = forms.FileField(
        label="Flood map file",
        help_text="The DSS-WISE Lite results .zip, or a .kmz, .kml or .geojson flood boundary.",
    )

    class Meta:
        model = InundationMap
        fields = ["name", "source", "scenario", "prepared_by", "prepared_on", "notes"]
        widgets = {"prepared_on": forms.DateInput(attrs={"type": "date"}), "notes": forms.Textarea(attrs={"rows": 2})}

    def clean_upload(self):
        upload = self.cleaned_data["upload"]
        suffix = Path(upload.name).suffix.lower()
        if suffix not in UPLOAD_SUFFIXES:
            raise forms.ValidationError("Upload a .zip, .kmz, .kml, .geojson or .gpkg file.")
        if upload.size > settings.DAMREADY_MAX_UPLOAD_MB * 1024 * 1024:
            raise forms.ValidationError(f"The file is larger than {settings.DAMREADY_MAX_UPLOAD_MB} MB.")
        return upload


class FeatureForm(forms.ModelForm):
    """Validates the properties of a feature sent by the map editor."""

    class Meta:
        model = AtRiskFeature
        fields = ["kind", "name", "address", "occupants", "arrival_minutes", "max_depth_ft", "notes"]
