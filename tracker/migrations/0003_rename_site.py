from django.db import migrations, models


def rename(apps, schema_editor):
    # Only the old default: a name an admin chose is left alone.
    apps.get_model("tracker", "SiteConfig").objects.filter(site_name="Admitpath").update(site_name="EduGo Tracker")


class Migration(migrations.Migration):
    dependencies = [("tracker", "0002_seed_documents")]
    operations = [
        migrations.AlterField("siteconfig", "site_name", models.CharField(default="EduGo Tracker", max_length=60)),
        migrations.RunPython(rename, migrations.RunPython.noop),
    ]
