from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("frontend", "0001_initial"),
    ]

    operations = [
        migrations.AlterField(
            model_name="userprofile",
            name="role",
            field=models.CharField(
                choices=[
                    ("client", "Клиент"),
                    ("manager", "Менеджер"),
                    ("admin", "Администратор"),
                ],
                default="client",
                max_length=10,
            ),
        ),
    ]
