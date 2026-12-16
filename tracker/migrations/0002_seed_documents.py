from django.db import migrations

ROWS = [("Passport", "", ""), ("Academic transcripts", "", ""), ("Degree certificate or expected-graduation letter", "", ""),
        ("English test score report", "", ""), ("CV", "", ""), ("Statement of purpose", "", ""),
        ("Reference letters", "", ""), ("Proof of funds", "", ""), ("Application fee paid", "", ""),
        ("Research proposal", "phd", "")]


def seed(apps, schema_editor):
    model = apps.get_model("tracker", "DocumentTemplate")
    for position, (name, level, country) in enumerate(ROWS):
        model.objects.create(name=name, level=level, country=country, position=position)


class Migration(migrations.Migration):
    dependencies = [("tracker", "0001_initial")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
