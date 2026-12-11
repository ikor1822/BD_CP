import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("service", "0002_workshopsettings")]
    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[],
            state_operations=[
                migrations.CreateModel(
                    name="CarModel",
                    fields=[
                        ("id", models.BigAutoField(primary_key=True, serialize=False)),
                        ("brand", models.CharField(max_length=100)),
                        ("model", models.CharField(max_length=100)),
                    ],
                    options={
                        "db_table": "car_models",
                        "managed": False,
                        "ordering": ["brand", "model"],
                    },
                ),
                migrations.RemoveField(model_name="car", name="brand"),
                migrations.RemoveField(model_name="car", name="model"),
                migrations.AddField(
                    model_name="car",
                    name="car_model",
                    field=models.ForeignKey(
                        db_column="model_id",
                        on_delete=django.db.models.deletion.DO_NOTHING,
                        related_name="cars",
                        to="service.carmodel",
                    ),
                ),
            ],
        )
    ]
