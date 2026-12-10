"""Family list P1: the sibling split on StudentProfile (mirrors scholarship 0221).

Three nullable small integers: `siblings_finished_tertiary`, `siblings_finished_away`,
`family_roster_version`. SCHEMA ONLY - no data migration and no backfill. An existing row keeps
NULL in all three, which reads as version 1 (the old meaning).

MIGRATE BY HAND, with the owner's yes, before the image that reads the columns goes live. The
Postgres DDL, with the ledger row in the SAME transaction:

    BEGIN;
    ALTER TABLE "api_student_profiles" ADD COLUMN "siblings_finished_tertiary" smallint NULL CHECK ("siblings_finished_tertiary" >= 0);
    ALTER TABLE "api_student_profiles" ADD COLUMN "siblings_finished_away" smallint NULL CHECK ("siblings_finished_away" >= 0);
    ALTER TABLE "api_student_profiles" ADD COLUMN "family_roster_version" smallint NULL CHECK ("family_roster_version" >= 0);
    INSERT INTO django_migrations (app, name, applied) VALUES ('courses', '0104_family_sibling_split', now());
    COMMIT;

Check the DDL against the postgresql schema editor before running (local `sqlmigrate` renders SQLite).
ROLLBACK: the columns may stay (the old image ignores them; they are nullable).

Numbered 0103 on the family line; renumbered to 0104 at the P6 join, after live's
0103_team_role_memberships.
"""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('courses', '0103_team_role_memberships'),
    ]

    operations = [
        migrations.AddField(
            model_name='studentprofile',
            name='siblings_finished_tertiary',
            field=models.PositiveSmallIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='studentprofile',
            name='siblings_finished_away',
            field=models.PositiveSmallIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='studentprofile',
            name='family_roster_version',
            field=models.PositiveSmallIntegerField(blank=True, null=True),
        ),
    ]
