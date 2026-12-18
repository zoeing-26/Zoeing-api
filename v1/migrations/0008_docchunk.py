import os

if os.getenv("DB_ENGINE", "postgres").lower() == "sqlite":
    from django.db import migrations, models

    class Migration(migrations.Migration):
        dependencies = [
            ("v1", "0007_country_materials_blocked_countries"),
        ]
        operations = [
            migrations.CreateModel(
                name="DocChunk",
                fields=[
                    ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                    ("source", models.CharField(max_length=500)),
                    ("heading", models.CharField(max_length=500)),
                    ("content", models.TextField()),
                    ("embedding", models.TextField(blank=True, default="")),
                ],
            ),
        ]
else:
    import pgvector.django.indexes
    import pgvector.django.vector
    from django.db import migrations, models
    from pgvector.django import VectorExtension

    class Migration(migrations.Migration):
        dependencies = [
            ("v1", "0007_country_materials_blocked_countries"),
        ]
        operations = [
            VectorExtension(),
            migrations.CreateModel(
                name="DocChunk",
                fields=[
                    ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                    ("source", models.CharField(max_length=500)),
                    ("heading", models.CharField(max_length=500)),
                    ("content", models.TextField()),
                    ("embedding", pgvector.django.vector.VectorField(dimensions=768)),
                ],
                options={
                    "indexes": [pgvector.django.indexes.HnswIndex(ef_construction=64, fields=["embedding"], m=16, name="docchunk_embedding_hnsw", opclasses=["vector_cosine_ops"])],
                },
            ),
        ]