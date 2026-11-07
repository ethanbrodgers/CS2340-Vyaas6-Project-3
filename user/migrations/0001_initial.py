import uuid

from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="TodoItem",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("label", models.CharField(max_length=255)),
                ("complete", models.BooleanField(default=False)),
                (
                    "children",
                    models.ManyToManyField(
                        blank=True,
                        related_name="parents",
                        symmetrical=False,
                        to="user.todoitem",
                    ),
                ),
            ],
        ),
    ]