from django import forms

from damready.upkeep.models import AnnualReview, Exercise


class ExerciseScheduleForm(forms.ModelForm):
    class Meta:
        model = Exercise
        fields = ["kind", "scheduled_for", "location", "facilitator"]
        widgets = {"scheduled_for": forms.DateInput(attrs={"type": "date"})}


class ExerciseLogForm(forms.ModelForm):
    class Meta:
        model = Exercise
        fields = [
            "kind", "conducted_on", "location", "facilitator", "participants", "scenario", "findings", "follow_up",
        ]  # fmt: skip
        widgets = {
            "conducted_on": forms.DateInput(attrs={"type": "date"}),
            "participants": forms.Textarea(attrs={"rows": 4}),
            "scenario": forms.Textarea(attrs={"rows": 3}),
            "findings": forms.Textarea(attrs={"rows": 4}),
            "follow_up": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["conducted_on"].required = True
        self.fields["participants"].required = True


class AnnualReviewForm(forms.ModelForm):
    class Meta:
        model = AnnualReview
        fields = [
            "reviewed_on", "reviewed_by", "contacts_verified", "maps_current", "changes_made",
            "submitted_to_agency_on", "notes",
        ]  # fmt: skip
        widgets = {
            "reviewed_on": forms.DateInput(attrs={"type": "date"}),
            "submitted_to_agency_on": forms.DateInput(attrs={"type": "date"}),
            "changes_made": forms.Textarea(attrs={"rows": 3}),
            "notes": forms.Textarea(attrs={"rows": 2}),
        }


class ConfirmContactForm(forms.Form):
    phone_primary = forms.CharField(label="Primary phone", max_length=40)
    phone_secondary = forms.CharField(label="Alternate phone", max_length=40, required=False)
    email = forms.EmailField(required=False)
    note = forms.CharField(
        label="Anything else the owner should know?",
        max_length=500,
        required=False,
        widget=forms.Textarea(attrs={"rows": 3}),
    )
