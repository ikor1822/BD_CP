import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("frontend", "0002_alter_userprofile_role"),
        ("service", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="userprofile",
            name="employee",
            field=models.OneToOneField(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                to="service.employee",
            ),
        ),
    ]
