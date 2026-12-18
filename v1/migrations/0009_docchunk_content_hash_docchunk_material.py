import os

if os.getenv("DB_ENGINE", "postgres").lower() == "sqlite":
    import django.db.models.deletion
    from django.db import migrations, models

    class Migration(migrations.Migration):
        dependencies = [
            ("v1", "0008_docchunk"),
        ]
        operations = [
            migrations.AddField(
                model_name="docchunk",
                name="content_hash",
                field=models.CharField(blank=True, default="", max_length=64),
            ),
            migrations.AddField(
                model_name="docchunk",
                name="material",
                field=models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="rag_chunk", to="v1.materials"),
            ),
        ]
else:
    import django.db.models.deletion
    from django.db import migrations, models

    class Migration(migrations.Migration):
        dependencies = [
            ("v1", "0008_docchunk"),
        ]
        operations = [
            migrations.AddField(
                model_name="docchunk",
                name="content_hash",
                field=models.CharField(blank=True, default="", max_length=64),
            ),
            migrations.AddField(
                model_name="docchunk",
                name="material",
                field=models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="rag_chunk", to="v1.materials"),
            ),
        ]