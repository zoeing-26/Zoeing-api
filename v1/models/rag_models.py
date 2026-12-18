import os

from django.db import models

EMBED_DIM = 768

_USE_PGVECTOR = True
try:
    if os.getenv("DB_ENGINE", "postgres").lower() == "sqlite":
        _USE_PGVECTOR = False
    else:
        from pgvector.django import HnswIndex, VectorField  # noqa: F401
except Exception:
    _USE_PGVECTOR = False

if _USE_PGVECTOR:
    from pgvector.django import HnswIndex, VectorField
else:
    HnswIndex = None
    VectorField = None


class DocChunk(models.Model):
    material = models.OneToOneField(
        "v1.Materials", null=True, blank=True,
        on_delete=models.CASCADE, related_name="rag_chunk",
    )
    content_hash = models.CharField(max_length=64, blank=True, default="")
    source = models.CharField(max_length=500)
    heading = models.CharField(max_length=500)
    content = models.TextField()
    if _USE_PGVECTOR:
        embedding = VectorField(dimensions=EMBED_DIM)
    else:
        embedding = models.TextField(blank=True, default="")

    if _USE_PGVECTOR:
        class Meta:
            indexes = [
                HnswIndex(
                    name="docchunk_embedding_hnsw",
                    fields=["embedding"],
                    m=16,
                    ef_construction=64,
                    opclasses=["vector_cosine_ops"],
                )
            ]
    else:
        class Meta:
            pass

    def __str__(self):
        return f"{self.source} :: {self.heading}"