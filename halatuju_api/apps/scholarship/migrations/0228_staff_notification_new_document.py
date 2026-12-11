"""Request #74: a second kind of staff notification, `new_document` (a student answered an outstanding item).

CHOICES ONLY - no column, no table, no index, no data. `kind` stays varchar(32); Django keeps choices in
Python, so this migration has NO SQL (`sqlmigrate` renders nothing for Postgres).

Numbered 0228 on top of TD-921's `0227_document_slot_grants` (0226 is left unused).

MIGRATE BY HAND, and only with the owner's yes. As there is no DDL, recording it is the ledger row alone.

PRE-CHECK (both must hold before the INSERT):

    SELECT count(*) FROM django_migrations
     WHERE app = 'scholarship' AND name = '0227_document_slot_grants';            -- must be 1
    SELECT count(*) FROM django_migrations
     WHERE app = 'scholarship' AND name = '0228_staff_notification_new_document'; -- must be 0

If 0227 is not yet in the ledger, apply that one first (it has DDL; its own docstring has the steps).

APPLY:

    INSERT INTO django_migrations (app, name, applied)
    VALUES ('scholarship', '0228_staff_notification_new_document', now());

ROLLBACK: safe; the old image never writes or reads a `new_document` row. Remove the ledger row:

    DELETE FROM django_migrations
     WHERE app = 'scholarship' AND name = '0228_staff_notification_new_document';
"""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('scholarship', '0227_document_slot_grants'),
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
