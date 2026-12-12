"""Store emergency levels as severity codes instead of numbers.

Version 1.0 stored flowcharts and level actions under "L1", "L2" and "L3",
which meant non-failure, potential failure and imminent failure in every
template. States number their levels differently (in Wisconsin, Level 1 is a
dam failure), so plans now store the severity itself.
"""

from django.db import migrations, models

FORWARD = {"L1": "nonfailure", "L2": "potential", "L3": "imminent"}
BACKWARD = {v: k for k, v in FORWARD.items()}


def convert(apps, mapping):
    CallTreeNode = apps.get_model("plans", "CallTreeNode")
    EmergencyActionPlan = apps.get_model("plans", "EmergencyActionPlan")
    for old, new in mapping.items():
        CallTreeNode.objects.filter(level=old).update(level=new)
    for plan in EmergencyActionPlan.objects.exclude(level_actions={}):
        actions = {mapping.get(key, key): value for key, value in (plan.level_actions or {}).items()}
        if actions != plan.level_actions:
            plan.level_actions = actions
            plan.save(update_fields=["level_actions"])


def forwards(apps, schema_editor):
    convert(apps, FORWARD)


def backwards(apps, schema_editor):
    convert(apps, BACKWARD)


class Migration(migrations.Migration):
    dependencies = [("plans", "0001_initial")]

    operations = [
        migrations.AlterField(
            model_name="calltreenode",
            name="level",
            field=models.CharField(help_text="Severity code: nonfailure, potential or imminent.", max_length=20),
        ),
        migrations.RunPython(forwards, backwards),
    ]
