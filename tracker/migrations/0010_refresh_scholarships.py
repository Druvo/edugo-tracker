import sys

from django.db import migrations

from tracker.services import reference


def refresh(apps, schema_editor):
    if "test" in sys.argv:  # tests make their own rows
        return
    reference.refresh(apps.get_model("tracker", "Scholarship"))


class Migration(migrations.Migration):
    dependencies = [("tracker", "0009_round_closed")]
    operations = [migrations.RunPython(refresh, migrations.RunPython.noop)]
