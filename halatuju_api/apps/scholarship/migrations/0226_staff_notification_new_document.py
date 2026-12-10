"""Request #74: a second kind of staff notification, `new_document` (a student answered an outstanding item).

CHOICES ONLY - no column, no table, no index, no data. `kind` stays varchar(32); Django keeps choices in
Python, so this migration has NO SQL (`sqlmigrate` renders nothing for Postgres).

MIGRATE BY HAND, and only with the owner's yes. As there is no DDL, recording it is the ledger row alone:

    INSERT INTO django_migrations (app, name, applied)
    VALUES ('scholarship', '0226_staff_notification_new_document', now());

It depends on `0225_first_submitted_at`. If 0225 is not yet in the ledger, apply that one first (it has DDL).
ROLLBACK: safe; the old image never writes or reads a `new_document` row.
"""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('scholarship', '0225_first_submitted_at'),
    ]

    operations = [
        migrations.AlterField(
            model_name='staffnotification',
            name='kind',
            field=models.CharField(choices=[('reviewer_note', 'A note in the org admin and reviewer notes'),
                                            ('new_document', 'A student answered an outstanding item')],
                                   max_length=32),
        ),
    ]
