import sys

from django.db import migrations

from tracker.services import reference


def load(apps, schema_editor):
    if "test" in sys.argv:  # tests make their own rows
        return
    reference.load(apps.get_model("tracker", "Destination"), apps.get_model("tracker", "Scholarship"))


class Migration(migrations.Migration):
    dependencies = [("tracker", "0006_more")]
    operations = [migrations.RunPython(load, migrations.RunPython.noop)]
