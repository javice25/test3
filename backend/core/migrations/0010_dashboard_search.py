import core.models
import django.db.models.deletion
import uuid
from django.db import migrations, models


def populate_opportunity_search_fields(apps, schema_editor):
    Opportunity = apps.get_model("core", "Opportunity")
    Membership = apps.get_model("core", "Membership")
    Parcel = apps.get_model("core", "Parcel")
    database_alias = schema_editor.connection.alias

    membership_ids = {
        (organization_id, user_id): membership_id
        for membership_id, organization_id, user_id in (
            Membership.objects.using(database_alias).values_list(
                "id",
                "organization_id",
                "user_id",
            )
        )
    }
    used_codes = {}
    opportunities = (
        Opportunity.objects.using(database_alias)
        .all()
        .order_by("organization_id", "id")
    )
    opportunity_batch = []

    def flush_batch():
        if not opportunity_batch:
            return
        Opportunity.objects.using(database_alias).bulk_update(
            opportunity_batch,
            ["code", "owner"],
            batch_size=500,
        )
        names_by_opportunity = {
            opportunity.pk: opportunity.name
            for opportunity in opportunity_batch
        }
        parcels = list(
            Parcel.objects.using(database_alias).filter(
                opportunity_id__in=names_by_opportunity,
            )
        )
        for parcel in parcels:
            parcel.name = names_by_opportunity[parcel.opportunity_id]
        Parcel.objects.using(database_alias).bulk_update(
            parcels,
            ["name"],
            batch_size=500,
        )
        opportunity_batch.clear()

    for opportunity in opportunities.iterator(chunk_size=500):
        organization_codes = used_codes.setdefault(
            opportunity.organization_id,
            set(),
        )
        stem = f"OPP-{opportunity.id.hex[:16].upper()}"
        code = stem
        suffix = 2
        while code in organization_codes:
            code = f"{stem}-{suffix}"
            suffix += 1
        organization_codes.add(code)

        opportunity.code = code
        opportunity.owner_id = membership_ids.get(
            (
                opportunity.organization_id,
                opportunity.created_by_id,
            )
        )
        opportunity_batch.append(opportunity)
        if len(opportunity_batch) == 500:
            flush_batch()
    flush_batch()


def backfill_audit_opportunity_links(apps, schema_editor):
    AuditEvent = apps.get_model("core", "AuditEvent")
    database_alias = schema_editor.connection.alias
    direct_models = {
        "core.approval": apps.get_model("core", "Approval"),
        "core.aianalysis": apps.get_model("core", "AIAnalysis"),
        "core.document": apps.get_model("core", "Document"),
        "core.financialscenario": apps.get_model(
            "core",
            "FinancialScenario",
        ),
        "core.opportunityassignment": apps.get_model(
            "core",
            "OpportunityAssignment",
        ),
        "core.task": apps.get_model("core", "Task"),
    }
    resource_links = {}
    for object_type, model in direct_models.items():
        resource_links[object_type] = {
            str(resource_id): (str(opportunity_id), organization_id)
            for resource_id, opportunity_id, organization_id in (
                model.objects.using(database_alias).values_list(
                    "id",
                    "opportunity_id",
                    "organization_id",
                )
            )
        }

    StageRecord = apps.get_model("core", "StageRecord")
    resource_links["core.stagerecord"] = {
        str(resource_id): (str(opportunity_id), organization_id)
        for resource_id, opportunity_id, organization_id in (
            StageRecord.objects.using(database_alias).values_list(
                "id",
                "opportunity_id",
                "opportunity__organization_id",
            )
        )
    }
    Comment = apps.get_model("core", "Comment")
    resource_links["core.comment"] = {
        str(resource_id): (
            str(opportunity_id or task_opportunity_id),
            organization_id,
        )
        for (
            resource_id,
            organization_id,
            opportunity_id,
            task_opportunity_id,
        ) in Comment.objects.using(database_alias).values_list(
            "id",
            "organization_id",
            "opportunity_id",
            "task__opportunity_id",
        )
        if opportunity_id or task_opportunity_id
    }

    update_batch = []
    events = (
        AuditEvent.objects.using(database_alias)
        .filter(object_type__in=resource_links)
        .order_by("id")
    )
    for event in events.iterator(chunk_size=500):
        if not isinstance(event.metadata, dict):
            continue
        if event.metadata.get("opportunity_id"):
            continue
        link = resource_links[event.object_type].get(event.object_id)
        if not link:
            continue
        opportunity_id, organization_id = link
        if organization_id != event.organization_id:
            continue
        event.metadata = {
            **event.metadata,
            "opportunity_id": opportunity_id,
        }
        update_batch.append(event)
        if len(update_batch) == 500:
            AuditEvent.objects.using(database_alias).bulk_update(
                update_batch,
                ["metadata"],
                batch_size=500,
            )
            update_batch.clear()
    if update_batch:
        AuditEvent.objects.using(database_alias).bulk_update(
            update_batch,
            ["metadata"],
            batch_size=500,
        )


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0009_collaboration"),
    ]

    operations = [
        migrations.AddField(
            model_name="opportunity",
            name="code",
            field=models.CharField(blank=True, max_length=40, null=True),
        ),
        migrations.AddField(
            model_name="opportunity",
            name="owner",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="owned_opportunities",
                to="core.membership",
            ),
        ),
        migrations.AddField(
            model_name="opportunity",
            name="target_date",
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="parcel",
            name="name",
            field=models.CharField(blank=True, max_length=200, null=True),
        ),
        migrations.CreateModel(
            name="OpportunityAssignment",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "membership",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="opportunity_assignments",
                        to="core.membership",
                    ),
                ),
                (
                    "opportunity",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="member_assignments",
                        to="core.opportunity",
                    ),
                ),
                (
                    "organization",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="opportunity_assignments",
                        to="core.organization",
                    ),
                ),
            ],
            options={
                "ordering": ["created_at", "id"],
            },
        ),
        migrations.AddField(
            model_name="opportunity",
            name="assigned_members",
            field=models.ManyToManyField(
                blank=True,
                related_name="assigned_opportunities",
                through="core.OpportunityAssignment",
                to="core.membership",
            ),
        ),
        migrations.RunPython(
            populate_opportunity_search_fields,
            migrations.RunPython.noop,
        ),
        migrations.RunPython(
            backfill_audit_opportunity_links,
            migrations.RunPython.noop,
        ),
        migrations.AlterField(
            model_name="opportunity",
            name="code",
            field=models.CharField(
                default=core.models.generate_opportunity_code,
                max_length=40,
            ),
        ),
        migrations.AlterField(
            model_name="parcel",
            name="name",
            field=models.CharField(blank=True, default="", max_length=200),
        ),
        migrations.AddIndex(
            model_name="opportunity",
            index=models.Index(
                fields=["organization", "target_date"],
                name="opportunity_org_target_idx",
            ),
        ),
        migrations.AddIndex(
            model_name="opportunity",
            index=models.Index(
                fields=["organization", "current_stage", "status"],
                name="opportunity_org_stage_idx",
            ),
        ),
        migrations.AddConstraint(
            model_name="opportunity",
            constraint=models.UniqueConstraint(
                fields=("organization", "code"),
                name="unique_opportunity_code_per_org",
            ),
        ),
        migrations.AddIndex(
            model_name="opportunityassignment",
            index=models.Index(
                fields=["organization", "opportunity"],
                name="opp_assign_org_opp_idx",
            ),
        ),
        migrations.AddIndex(
            model_name="opportunityassignment",
            index=models.Index(
                fields=["organization", "membership"],
                name="opp_assign_org_member_idx",
            ),
        ),
        migrations.AddConstraint(
            model_name="opportunityassignment",
            constraint=models.UniqueConstraint(
                fields=("opportunity", "membership"),
                name="unique_opportunity_member_assignment",
            ),
        ),
    ]
