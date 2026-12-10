"""First submit date decides "old" (owner ruling "old b").

One nullable timestamp, `first_submitted_at`, on ScholarshipApplication. SCHEMA ONLY - no default,
no backfill, no data migration. `services.confirmation.confirm_profile` sets it at the first submit,
and `services.offer_sync.revert_if_profile_incomplete` copies `profile_completed_at` into it before a
send-back clears that stamp (both only when it is empty; nothing ever clears it). A row without it
(every row today) reads exactly as before, from `profile_completed_at`.

MIGRATE BY HAND, and only with the owner's yes, before the image that reads the column goes live.
The Postgres DDL, with the ledger row in the SAME transaction:

    BEGIN;
    ALTER TABLE "scholarship_applications" ADD COLUMN "first_submitted_at" timestamp with time zone NULL;
    INSERT INTO django_migrations (app, name, applied) VALUES ('scholarship', '0225_first_submitted_at', now());
    COMMIT;

It depends on `0224_profession_choices_job_split` (choices only: no SQL). If 0224 is not yet in the
ledger, record it first, in the same transaction, or Django refuses the history later:

    INSERT INTO django_migrations (app, name, applied) VALUES ('scholarship', '0224_profession_choices_job_split', now());

Check the DDL against the postgresql schema editor before running (local `sqlmigrate` renders SQLite).
ROLLBACK: safe; the column may stay (the old image ignores it; it is nullable).
"""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('scholarship', '0224_profession_choices_job_split'),
    ]

    operations = [
        migrations.AddField(
            model_name='scholarshipapplication',
            name='first_submitted_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
