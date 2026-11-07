from django.db import migrations


def copy_legacy_todo(apps, schema_editor):
    database = schema_editor.connection
    tables = set(database.introspection.table_names())
    legacy_model_table = "todo_todoitem"
    legacy_children_table = "todo_todoitem_children"
    if legacy_model_table not in tables:
        return

    todo_item = apps.get_model("user", "TodoItem")
    target_model = database.ops.quote_name(todo_item._meta.db_table)
    legacy_model = database.ops.quote_name(legacy_model_table)
    with database.cursor() as cursor:
        cursor.execute(f"SELECT id, label, complete FROM {legacy_model}")
        rows = cursor.fetchall()
        if rows:
            cursor.executemany(
                f"INSERT INTO {target_model} (id, label, complete) VALUES (%s, %s, %s)",
                rows,
            )

        if legacy_children_table not in tables:
            return
        through_model = todo_item._meta.get_field("children").remote_field.through
        target_children = database.ops.quote_name(through_model._meta.db_table)
        legacy_children = database.ops.quote_name(legacy_children_table)
        relation_columns = [
            field.column for field in through_model._meta.fields if field.many_to_one
        ]
        quoted_columns = [database.ops.quote_name(column) for column in relation_columns]
        cursor.execute(
            f"SELECT {quoted_columns[0]}, {quoted_columns[1]} FROM {legacy_children}"
        )
        relations = cursor.fetchall()
        if relations:
            cursor.executemany(
                f"INSERT INTO {target_children} "
                f"({quoted_columns[0]}, {quoted_columns[1]}) VALUES (%s, %s)",
                relations,
            )


class Migration(migrations.Migration):
    dependencies = [("user", "0001_initial")]

    operations = [migrations.RunPython(copy_legacy_todo, migrations.RunPython.noop)]