import json
import math
import os
import re

from django.utils.text import Truncator

_USE_PGVECTOR = True
try:
    if os.getenv("DB_ENGINE", "postgres").lower() == "sqlite":
        _USE_PGVECTOR = False
except Exception:
    _USE_PGVECTOR = False

_IS_SQLITE = os.getenv("DB_ENGINE", "postgres").lower() == "sqlite"

if _USE_PGVECTOR:
    from pgvector.django import CosineDistance

from v1.models.rag_models import DocChunk
from v1.rag.llm import embed_query, generate
from v1.constants import SYSTEM_PROMPT
import configs as cfg


class InvalidProductSelection(ValueError):
    pass


PRODUCT_REFERENCE = re.compile(r"\b(?:this|that)\s+(?:product|one|model|bearing|option)\b", re.I)
ENTRY_REFERENCE = re.compile(r"(?:\b(?:entry|product|candidate)\s+)?\[(\d+)\]", re.I)


def _parse_vec(raw):
    if raw is None:
        return None
    if isinstance(raw, (list, tuple)):
        return [float(x) for x in raw]
    if isinstance(raw, str):
        raw = raw.strip()
        if not raw:
            return None
        try:
            data = json.loads(raw)
            if isinstance(data, (list, tuple)):
                return [float(x) for x in data]
        except Exception:
            return None
    return None


def _cosine(a, b):
    if not a or not b or len(a) != len(b):
        return -1.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return -1.0
    return dot / (na * nb)


def _has_key():
    return bool(cfg.GEMINI_API_KEY)


def _keyword_score(text, question):
    q_terms = set(re.findall(r"[a-z0-9]+", question.lower()))
    if not q_terms:
        return 0.0
    t = (text or "").lower()
    hits = sum(1 for term in q_terms if term in t)
    return hits / len(q_terms)


def _rank_chunks(chunks, question, k):
    chunks = list(chunks)
    if not chunks:
        return []
    limit = k or cfg.RAG_TOP_K
    qvec = None
    if _has_key():
        try:
            qvec = embed_query(question)
        except Exception:
            qvec = None

    scored = []
    for c in chunks:
        cvec = _parse_vec(getattr(c, "embedding", None))
        if qvec is not None and cvec is not None:
            score = _cosine(qvec, cvec)
        else:
            score = _keyword_score(getattr(c, "content", "") + " " + getattr(c, "heading", ""), question)
        scored.append((score, c))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [c for _, c in scored[:limit]]


def _nearest_chunks(queryset, question, k):
    if _USE_PGVECTOR:
        if not _USE_PGVECTOR:
            return []
        return queryset.annotate(
            distance=CosineDistance("embedding", embed_query(question))
        ).order_by("distance")[: k or cfg.RAG_TOP_K]
    # SQLite path
    return _rank_chunks(queryset, question, k or cfg.RAG_TOP_K)


def retrieve(question, k=None):
    if _USE_PGVECTOR:
        qs = _nearest_chunks(DocChunk.objects.all(), question, k)
        out = []
        for c in qs:
            try:
                score = round(1 - c.distance, 4)
            except Exception:
                score = 0.0
            out.append({
                "source": c.source,
                "heading": c.heading,
                "content": c.content,
                "score": score,
            })
        return out
    # SQLite
    chunks = _nearest_chunks(DocChunk.objects.all(), question, k or cfg.RAG_TOP_K)
    out = []
    for c in chunks:
        out.append({
            "source": c.source,
            "heading": c.heading,
            "content": c.content,
            "score": 0.0,
        })
    return out


def _availability(material):
    count = material.count or 0
    if count == 1:
        return "1 unit in stock"
    if count > 1:
        return f"{count} units in stock"
    return "Out of stock"


def _format_reason(reason, candidates):
    if not isinstance(reason, str):
        return ""

    def replace_reference(match):
        index = int(match[1])
        if 1 <= index <= len(candidates):
            material = candidates[index - 1].material
            return material.product_code or material.name or "the referenced product"
        return "the referenced product"

    reason = ENTRY_REFERENCE.sub(replace_reference, reason)
    return Truncator(" ".join(reason.split())).chars(240)


def _fallback_products(candidates, result_limit):
    products = []
    seen = set()
    for chunk in candidates:
        material = chunk.material
        if material is None or material.pk in seen:
            continue
        seen.add(material.pk)
        description = " ".join((material.description or "").split())
        products.append({
            "name": (material.name or "").strip() or material.product_code,
            "product_code": material.product_code,
            "availability": _availability(material),
            "description": Truncator(description).chars(180),
            "reason": "Relevant match for your query.",
            "url": f"/material/{material.pk}",
        })
        if len(products) >= result_limit:
            break
    return {"products": products}


def answer(question, k=None, previous_question="", previous_product_id=None):
    if _USE_PGVECTOR is False and not _IS_SQLITE:
        return {"products": []}
    linked_chunks = DocChunk.objects.filter(material__isnull=False).select_related("material")
    references_product = PRODUCT_REFERENCE.search(question)
    focused = None
    if references_product and previous_product_id is not None:
        focused = linked_chunks.filter(material_id=previous_product_id).first()

    if focused:
        peers_qs = linked_chunks.filter(material__sub_category_id=focused.material.sub_category_id).exclude(pk=focused.pk)
        peers = []
        if _USE_PGVECTOR:
            peers = list(
                peers_qs.annotate(distance=CosineDistance("embedding", focused.embedding if not isinstance(focused.embedding, str) else None))
                .order_by("distance")[: (k or cfg.RAG_TOP_K) - 1]
            ) if False else []
        # manual fallback for sqlite/peers
        target_vec = _parse_vec(getattr(focused, "embedding", None))
        scored_peers = []
        for c in peers_qs:
            cvec = _parse_vec(getattr(c, "embedding", None))
            if target_vec is not None and cvec is not None:
                score = _cosine(target_vec, cvec)
            else:
                score = _keyword_score(getattr(c, "content", ""), question)
            scored_peers.append((score, c))
        scored_peers.sort(key=lambda x: x[0], reverse=True)
        peers = [c for _, c in scored_peers[: (k or cfg.RAG_TOP_K) - 1]]
        candidates = [focused, *peers]
    else:
        search_query = question
        if references_product and previous_question:
            search_query = f"{question}\nPrevious question: {previous_question}"

        retrieval_k = (k or cfg.RAG_TOP_K) * 3
        if _USE_PGVECTOR:
            candidates = list(_nearest_chunks(linked_chunks, search_query, retrieval_k))
        else:
            candidates = _nearest_chunks(linked_chunks, search_query, retrieval_k)

    if not candidates:
        return {"products": []}

    result_limit = k or cfg.RAG_TOP_K

    # Try LLM selection if possible
    if _has_key():
        try:
            context = "\n\n".join(
                f"[{i}] {chunk.content}\nAvailability: {_availability(chunk.material)}"
                for i, chunk in enumerate(candidates, 1)
            )
            prompt = (
                f"<context>\n{context}\n</context>\n\n"
                f"Maximum products to return: {result_limit}\n"
                f"Previous question: {previous_question}\n"
                f"Current question: {question}"
            )
            if focused:
                prompt += (
                    "\nEntry [1] is the product referred to in the current question. Return only entry [1] "
                    "with a reason that directly answers the question. Compare with the other entries when "
                    "relevant. If the catalog does not establish an advantage, explain the documented use case "
                    "and say what comparative information is missing."
                )
            response = generate(prompt, SYSTEM_PROMPT, response_mime_type="application/json")
            if response:
                selection = json.loads(response)
                if isinstance(selection, list):
                    single_product = re.search(
                        r"\b(?:any|only|just|exactly)\s+(?:one|1)\b|"
                        r"\b(?:give me|pick|choose|recommend|suggest|show me)\s+(?:one|1)(?:\s+(?:product|option|model)\b|\s*[.!?]*$)",
                        question,
                        re.IGNORECASE,
                    )
                    products = []
                    seen = set()
                    for item in selection:
                        if not isinstance(item, dict):
                            continue
                        index = item.get("index")
                        if type(index) is not int or not 1 <= index <= len(candidates) or index in seen:
                            continue
                        if focused and index != 1:
                            continue
                        seen.add(index)
                        material = candidates[index - 1].material
                        description = " ".join((material.description or "").split())
                        reason = item.get("reason")
                        products.append({
                            "name": (material.name or "").strip() or material.product_code,
                            "product_code": material.product_code,
                            "availability": _availability(material),
                            "description": Truncator(description).chars(180),
                            "reason": _format_reason(reason, candidates),
                            "url": f"/material/{material.pk}",
                        })
                        if focused or single_product or len(products) >= result_limit:
                            break
                    if products:
                        return {"products": products}
        except Exception:
            pass

    # Fallback: return top candidates directly
    return _fallback_products(candidates, result_limit)