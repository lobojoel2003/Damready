from __future__ import annotations

from django import forms

from damready.plans.models import Contact, EmergencyActionPlan, PlanHolder
from damready.plans.state_template import template_choices


class PlanSettingsForm(forms.ModelForm):
    template_code = forms.ChoiceField(label="State template", choices=template_choices)

    class Meta:
        model = EmergencyActionPlan
        fields = ["template_code", "prepared_by", "effective_date", "status"]
        widgets = {"effective_date": forms.DateInput(attrs={"type": "date"})}


class ContactForm(forms.ModelForm):
    confirmed_now = forms.BooleanField(
        label="I confirmed these details with this person today",
        required=False,
    )

    class Meta:
        model = Contact
        fields = [
            "category", "name", "title", "agency", "phone_primary", "phone_secondary",
            "email", "available_24h", "notes",
        ]  # fmt: skip
        widgets = {
            "phone_primary": forms.TextInput(attrs={"type": "tel", "autocomplete": "tel"}),
            "phone_secondary": forms.TextInput(attrs={"type": "tel"}),
        }


class PlanHolderForm(forms.ModelForm):
    class Meta:
        model = PlanHolder
        fields = ["name", "organization", "location", "copies", "provided_on"]
        widgets = {"provided_on": forms.DateInput(attrs={"type": "date"})}


class PlanTextForm(forms.Form):
    """Editable text: the template's free-text sections, level actions and termination."""

    def __init__(self, plan: EmergencyActionPlan, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.plan = plan
        template = plan.template
        for section in template.text_sections:
            self.fields[f"section_{section.id}"] = forms.CharField(
                label=section.heading,
                required=False,
                widget=forms.Textarea(attrs={"rows": 6}),
                initial=plan.text_for(section.id),
            )
        for level in template.levels:
            self.fields[f"actions_{level.code}"] = forms.CharField(
                label=f"{level.name}: owner's actions",
                required=False,
                help_text="One action per line, in the order they should be done.",
                widget=forms.Textarea(attrs={"rows": 7}),
                initial="\n".join(plan.actions_for(level.code)),
            )
        self.fields["termination"] = forms.CharField(
            label="Termination and follow-up",
            required=False,
            widget=forms.Textarea(attrs={"rows": 6}),
            initial=plan.termination(),
        )

    def save(self) -> EmergencyActionPlan:
        plan, template, data = self.plan, self.plan.template, self.cleaned_data
        section_text = {}
        for section in template.text_sections:
            value = data[f"section_{section.id}"].strip()
            default = section.default.replace("{dam}", plan.dam.name).strip()
            if value and " ".join(value.split()) != " ".join(default.split()):
                section_text[section.id] = value
        level_actions = {}
        for level in template.levels:
            value = data[f"actions_{level.code}"].strip()
            if value and value.splitlines() != list(level.default_actions):
                level_actions[level.code] = value
        termination = data["termination"].strip()
        if " ".join(termination.split()) == " ".join(template.termination_default.split()):
            termination = ""
        plan.section_text, plan.level_actions, plan.termination_text = section_text, level_actions, termination
        plan.save(update_fields=["section_text", "level_actions", "termination_text", "updated_at"])
        return plan


class PublishForm(forms.Form):
    summary = forms.CharField(
        label="What changed in this revision?",
        widget=forms.Textarea(attrs={"rows": 4}),
        help_text="This goes in the record of revisions that inspectors review.",
    )
