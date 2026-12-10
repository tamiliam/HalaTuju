"""Family list P1: the sibling split on ScholarshipApplication, and "Elder" dropped from a label.

Three nullable small integers: `siblings_finished_tertiary`, `siblings_finished_away`,
`family_roster_version`. SCHEMA ONLY - no data migration and no backfill. An existing row keeps
NULL in all three, which `family.py` reads as version 1 (the old meaning), so no stored count moves.

The `household_member` AlterField changes two choice LABELS only ("Elder brother" -> "Brother",
"Elder sister" -> "Sister"). Choices are not stored in the database: it emits no SQL.

MIGRATE BY HAND, with the owner's yes, before the image that reads the columns goes live. The
Postgres DDL, with the ledger row in the SAME transaction:

    BEGIN;
    ALTER TABLE "scholarship_applications" ADD COLUMN "siblings_finished_tertiary" smallint NULL CHECK ("siblings_finished_tertiary" >= 0);
    ALTER TABLE "scholarship_applications" ADD COLUMN "siblings_finished_away" smallint NULL CHECK ("siblings_finished_away" >= 0);
    ALTER TABLE "scholarship_applications" ADD COLUMN "family_roster_version" smallint NULL CHECK ("family_roster_version" >= 0);
    INSERT INTO django_migrations (app, name, applied) VALUES ('scholarship', '0221_family_sibling_split', now());
    COMMIT;

Check the DDL against the postgresql schema editor before running (local `sqlmigrate` renders SQLite).
ROLLBACK: the columns may stay (the old image ignores them; they are nullable).
"""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('scholarship', '0220_cohort_no_default_bars'),
    ]

    operations = [
        migrations.AddField(
            model_name='scholarshipapplication',
            name='siblings_finished_tertiary',
            field=models.PositiveSmallIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='scholarshipapplication',
            name='siblings_finished_away',
            field=models.PositiveSmallIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='scholarshipapplication',
            name='family_roster_version',
            field=models.PositiveSmallIntegerField(blank=True, null=True),
        ),
        migrations.AlterField(
            model_name='applicantdocument',
            name='household_member',
            field=models.CharField(blank=True, choices=[('', 'Not applicable'), ('father', 'Father'), ('mother', 'Mother'), ('guardian', 'Legal guardian'), ('brother', 'Brother'), ('sister', 'Sister')], default='', help_text='Salary-route income docs only — whose IC/salary slip/EPF this is. Blank for all other documents.', max_length=10),
        ),
    ]
