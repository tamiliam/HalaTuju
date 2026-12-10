"""Family list P2, review round 3 must-fix (owner ruling A): the day-7 catch-up stamp.

One nullable timestamp, `family_catch_up_at`, on ScholarshipApplication. SCHEMA ONLY - no default,
no backfill, no data migration. `family_quiet_sync --catch-up --apply` (`family_catch_up.py`) sets it
when it clears an old case's notify stamp so the hourly sweep sends the normal email once. A row
with it is never caught up again. A row without it (every row today) reads exactly as before.

MIGRATE BY HAND, and only with the owner's yes, before the image that reads the column goes live.
The Postgres DDL, with the ledger row in the SAME transaction:

    BEGIN;
    ALTER TABLE "scholarship_applications" ADD COLUMN "family_catch_up_at" timestamp with time zone NULL;
    INSERT INTO django_migrations (app, name, applied) VALUES ('scholarship', '0223_family_catch_up_at', now());
    COMMIT;

Check the DDL against the postgresql schema editor before running (local `sqlmigrate` renders SQLite).
ROLLBACK: safe; the column may stay (the old image ignores it; it is nullable).
"""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('scholarship', '0222_earners_frozen_at'),
    ]

    operations = [
        migrations.AddField(
            model_name='scholarshipapplication',
            name='family_catch_up_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
