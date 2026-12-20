from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("therapy", "0004_handassessment"),
    ]

    operations = [
        migrations.CreateModel(
            name="SessionReport",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("report_data", models.JSONField(blank=True, default=dict)),
                ("report_text", models.TextField(blank=True)),
                ("status", models.CharField(choices=[("pending", "Pending"), ("generated", "Generated"), ("failed", "Failed")], default="pending", max_length=12)),
                ("model_name", models.CharField(default="llama3.2:3b", max_length=100)),
                ("error_message", models.TextField(blank=True)),
                ("generated_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("session", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="ai_report", to="therapy.session")),
            ],
            options={"ordering": ["-created_at"]},
        ),
    ]
