from django.db import migrations


EXPECTED_STAGE_SEQUENCES = set(range(1, 10))


def reset_pre_beta_opportunities_to_stage_two(apps, schema_editor):
    Opportunity = apps.get_model("core", "Opportunity")
    StageRecord = apps.get_model("core", "StageRecord")
    database_alias = schema_editor.connection.alias

    opportunities = list(
        Opportunity.objects.using(database_alias)
        .filter(current_stage__gt=2)
        .values_list("pk", "status")
    )

    for opportunity_id, _opportunity_status in opportunities:
        stage_sequences = set(
            StageRecord.objects.using(database_alias)
            .filter(opportunity_id=opportunity_id)
            .values_list("sequence", flat=True)
        )
        if stage_sequences != EXPECTED_STAGE_SEQUENCES:
            raise RuntimeError(
                "Cannot reset pre-Beta opportunity "
                f"{opportunity_id}: expected stage sequences 1 through 9."
            )

    for opportunity_id, opportunity_status in opportunities:
        stages = StageRecord.objects.using(database_alias).filter(
            opportunity_id=opportunity_id
        )
        stages.filter(sequence__gte=2).update(status="locked")
        stages.filter(sequence=1).update(status="completed")
        stages.filter(sequence=2).update(status="current")

        opportunity_updates = {"current_stage": 2}
        if opportunity_status == "completed":
            opportunity_updates["status"] = "active"
        Opportunity.objects.using(database_alias).filter(
            pk=opportunity_id
        ).update(**opportunity_updates)


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0003_stage_approval_workflow"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="stagetransition",
            name="one_forward_transition_per_stage",
        ),
        migrations.RunPython(
            reset_pre_beta_opportunities_to_stage_two,
            migrations.RunPython.noop,
        ),
    ]
