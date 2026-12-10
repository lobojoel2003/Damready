from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm

from damready.core.models import Organization


class SignupForm(UserCreationForm):
    email = forms.EmailField(help_text="Used for drill reminders and password resets.")
    organization_name = forms.CharField(
        label="Dam owner name",
        max_length=200,
        help_text="Your farm, association, camp, town or company.",
    )
    organization_kind = forms.ChoiceField(label="Type of owner", choices=Organization.Kind.choices)
    state = forms.CharField(
        max_length=2,
        min_length=2,
        help_text="Two-letter code of the state the dam is in, e.g. WI.",
        widget=forms.TextInput(attrs={"style": "text-transform:uppercase", "autocomplete": "address-level1"}),
    )

    class Meta(UserCreationForm.Meta):
        model = get_user_model()
        fields = ("username", "email")

    def clean_state(self):
        return self.cleaned_data["state"].upper()
