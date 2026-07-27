import django.db.models.deletion
import uuid
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0007_ai_analysis"),
    ]

    operations = [
        migrations.CreateModel(
            name="Document",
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
                (
                    "document_group_id",
                    models.UUIDField(default=uuid.uuid4, editable=False),
                ),
                ("version", models.PositiveIntegerField(default=1)),
                ("is_current", models.BooleanField(default=True)),
                ("original_filename", models.CharField(max_length=255)),
                ("extension", models.CharField(max_length=10)),
                (
                    "reported_content_type",
                    models.CharField(max_length=150),
                ),
                (
                    "detected_content_type",
                    models.CharField(max_length=150),
                ),
                ("size_bytes", models.PositiveBigIntegerField()),
                ("sha256", models.CharField(max_length=64)),
                (
                    "storage_key",
                    models.CharField(max_length=500, unique=True),
                ),
                (
                    "scan_status",
                    models.CharField(
                        choices=[
                            ("pending", "Pending"),
                            ("scanning", "Scanning"),
                            ("clean", "Clean"),
                            ("infected", "Infected"),
                            ("failed", "Failed"),
                        ],
                        default="pending",
                        max_length=20,
                    ),
                ),
                (
                    "scanner_provider",
                    models.CharField(blank=True, max_length=100),
                ),
                (
                    "scanner_version",
                    models.CharField(blank=True, max_length=100),
                ),
                (
                    "safe_error_code",
                    models.CharField(blank=True, max_length=100),
                ),
                (
                    "safe_error_message",
                    models.CharField(blank=True, max_length=500),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "scan_started_at",
                    models.DateTimeField(blank=True, null=True),
                ),
                (
                    "scan_completed_at",
                    models.DateTimeField(blank=True, null=True),
                ),
                (
                    "released_at",
                    models.DateTimeField(blank=True, null=True),
                ),
                (
                    "failed_at",
                    models.DateTimeField(blank=True, null=True),
                ),
                (
                    "archived_at",
                    models.DateTimeField(blank=True, null=True),
                ),
                (
                    "archived_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="archived_documents",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "created_by",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="created_documents",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "opportunity",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="documents",
                        to="core.opportunity",
                    ),
                ),
                (
                    "organization",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="documents",
                        to="core.organization",
                    ),
                ),
                (
                    "replaces",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="replacements",
                        to="core.document",
                    ),
                ),
                (
                    "scan_job",
                    models.OneToOneField(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="document_scan",
                        to="core.job",
                    ),
                ),
                (
                    "stage_record",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="documents",
                        to="core.stagerecord",
                    ),
                ),
            ],
            options={
                "ordering": ["-created_at"],
                "indexes": [
                    models.Index(
                        fields=[
                            "organization",
                            "opportunity",
                            "-created_at",
                        ],
                        name="document_tenant_opp_idx",
                    ),
                    models.Index(
                        fields=[
                            "organization",
                            "scan_status",
                            "-created_at",
                        ],
                        name="document_tenant_scan_idx",
                    ),
                    models.Index(
                        fields=["document_group_id", "-version"],
                        name="document_group_version_idx",
                    ),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("document_group_id", "version"),
                        name="unique_document_group_version",
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("is_current", True)),
                        fields=("document_group_id",),
                        name="one_current_document_version",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("version__gte", 1)),
                        name="document_version_at_least_one",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("size_bytes__gte", 1),
                            ("size_bytes__lte", 26214400),
                        ),
                        name="document_size_valid",
                    ),
                ],
            },
        ),
    ]
