"""S6e sprint part 1a: the mentor meeting rhythm and the handover note.

ADDITIVE: two columns, both NOT NULL with a DATABASE default, so the image still serving between
migrate and deploy (which never names them) keeps inserting rows.
- `MentorAssignment.handover_note` (text, default '').
- `ScholarshipCohort.mentor_meet_every_days` (smallint, default 60, >= 0).

⚠ WHY THE COHORT COLUMN IS HAND-WRITTEN SQL, NOT `AddField` (the 0212 / 0218 / 0219 reason): on
SQLite (the test database) a NOT NULL `AddField` REBUILDS `scholarship_cohorts` from Django's state,
and that table keeps a column the state no longer names (`bucket_b_margin`, TD-226, 0211). The
rebuild silently dropped it and `test_a317_retired_columns` caught that. A plain ADD COLUMN never
rebuilds, on either database. The state still gets the `AddField`. `mentor_assignments` keeps no
retired column, so its `AddField` stays as generated.

⚠ HAND-WRITTEN POSTGRES DDL - do NOT paste `sqlmigrate` (it renders for SQLite). Migrate by hand,
only with the owner's yes, before the image that reads the columns goes live:

    BEGIN;
    SET LOCAL lock_timeout = '5s';
    ALTER TABLE "mentor_assignments" ADD COLUMN "handover_note" text DEFAULT '' NOT NULL;
    ALTER TABLE "scholarship_cohorts" ADD COLUMN IF NOT EXISTS "mentor_meet_every_days" smallint DEFAULT 60 NOT NULL
        CHECK ("mentor_meet_every_days" >= 0);
    INSERT INTO django_migrations (app, name, applied)
        VALUES ('scholarship', '0229_mentor_meet_every_days_handover_note', now());
    COMMIT;

The cohort line is `_ADD_RHYTHM['postgresql']` below, word for word; the assignment line is what the
generated `AddField` runs (no IF NOT EXISTS). Check the `mentor_assignments` table name against `MentorAssignment._meta.db_table` before running.
No RLS step: a column on an existing table inherits that table's policies.
"""

from django.db import migrations, models

_ADD_RHYTHM = {
    'postgresql': ('ALTER TABLE "scholarship_cohorts" ADD COLUMN IF NOT EXISTS "mentor_meet_every_days" '
                   'smallint DEFAULT 60 NOT NULL CHECK ("mentor_meet_every_days" >= 0)'),
    'sqlite': ('ALTER TABLE "scholarship_cohorts" ADD COLUMN "mentor_meet_every_days" '
               'smallint unsigned DEFAULT 60 NOT NULL CHECK ("mentor_meet_every_days" >= 0)'),
}


def _give_up_rather_than_queue(schema_editor):
    if schema_editor.connection.vendor == 'postgresql':
        schema_editor.execute("SET LOCAL lock_timeout = '5s'")


def _add_rhythm(apps, schema_editor):
    _give_up_rather_than_queue(schema_editor)
    schema_editor.execute(_ADD_RHYTHM[schema_editor.connection.vendor])


def _drop_rhythm(apps, schema_editor):
    _give_up_rather_than_queue(schema_editor)
    schema_editor.execute('ALTER TABLE "scholarship_cohorts" DROP COLUMN "mentor_meet_every_days"')


class Migration(migrations.Migration):

    dependencies = [
        ('scholarship', '0228_staff_notification_new_document'),
    ]

    operations = [
        migrations.AddField(
            model_name='mentorassignment',
            name='handover_note',
            field=models.TextField(blank=True, db_default='', default=''),
        ),
        migrations.SeparateDatabaseAndState(
            database_operations=[migrations.RunPython(_add_rhythm, _drop_rhythm)],
            state_operations=[
                migrations.AddField(
                    model_name='scholarshipcohort',
                    name='mentor_meet_every_days',
                    field=models.PositiveSmallIntegerField(db_default=60, default=60, help_text='Mentoring rhythm: a mentor meets each scholar at least every this many days.'),
                ),
            ],
        ),
    ]
