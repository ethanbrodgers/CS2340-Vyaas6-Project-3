from django.conf import settings
from django.db import migrations


def create_default_profiles(apps, schema_editor):
    profile_model = apps.get_model("accounts", "UserProfile")
    user_model = apps.get_model(*settings.AUTH_USER_MODEL.split("."))
    database = schema_editor.connection.alias
    user_ids = user_model.objects.using(database).values_list("pk", flat=True)
    profiles = [profile_model(user_id=user_id, role="user") for user_id in user_ids]
    profile_model.objects.using(database).bulk_create(profiles)


class Migration(migrations.Migration):
    dependencies = [("accounts", "0001_initial")]

    operations = [migrations.RunPython(create_default_profiles, migrations.RunPython.noop)]