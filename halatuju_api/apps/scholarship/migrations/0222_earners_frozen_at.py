"""Family list P2 ("Family ruling A"): the decision stamps the earner list.

One nullable timestamp, `earners_frozen_at`, on ScholarshipApplication. SCHEMA ONLY - no default,
no backfill, no data migration. The freeze (`family_earners.freeze_earners_on_save`) sets it at the
moment it writes `income_working_members` into a case entering a decided status. A row without it
(every row today, and an old decided row for ever) reads exactly as before.

MIGRATE BY HAND, and only with the owner's yes, before the image that reads the column goes live.
The Postgres DDL, with the ledger row in the SAME transaction:

    BEGIN;
    ALTER TABLE "scholarship_applications" ADD COLUMN "earners_frozen_at" timestamp with time zone NULL;
    INSERT INTO django_migrations (app, name, applied) VALUES ('scholarship', '0222_earners_frozen_at', now());
    COMMIT;

Check the DDL against the postgresql schema editor before running (local `sqlmigrate` renders SQLite).
ROLLBACK: safe; the column may stay (the old image ignores it; it is nullable).
"""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('scholarship', '0221_family_sibling_split'),
    ]

    operations = [
        migrations.AddField(
            model_name='scholarshipapplication',
            name='earners_frozen_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
