import json
import re

from django.utils.text import Truncator
from pgvector.django import CosineDistance
from v1.models.rag_models import DocChunk
from v1.rag.llm import embed_query,generate
from v1.constants import SYSTEM_PROMPT
import configs as cfg


class InvalidProductSelection(ValueError):
    pass


PRODUCT_REFERENCE = re.compile(r"\b(?:this|that)\s+(?:product|one|model|bearing|option)\b", re.I)
ENTRY_REFERENCE = re.compile(r"(?:\b(?:entry|product|candidate)\s+)?\[(\d+)\]", re.I)


def _nearest_chunks(queryset, question, k):
    return queryset.annotate(
        distance=CosineDistance("embedding", embed_query(question))
    ).order_by("distance")[:k or cfg.RAG_TOP_K]


def retrieve(question, k=None):
    qs = _nearest_chunks(DocChunk.objects.all(), question, k)
    return [
        {
            "source" : c.source,
            "heading" : c.heading,
            "content" : c.content,
            "score" : round(1 - c.distance, 4),
        }
        for c in qs
    ]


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


def answer(question, k=None, previous_question="", previous_product_id=None):
    linked_chunks = DocChunk.objects.filter(material__isnull=False).select_related("material")
    references_product = PRODUCT_REFERENCE.search(question)
    focused = None
    if references_product and previous_product_id is not None:
        focused = linked_chunks.filter(material_id=previous_product_id).first()

    if focused:
        # Compare against nearby products in the same catalog subcategory.
        peers = (
            linked_chunks.filter(material__sub_category_id=focused.material.sub_category_id)
            .exclude(pk=focused.pk)
            .annotate(distance=CosineDistance("embedding", focused.embedding))
            .order_by("distance")[:(k or cfg.RAG_TOP_K) - 1]
        )
        candidates = [focused, *peers]
    else:
        search_query = question
        if references_product and previous_question:
            search_query = f"{question}\nPrevious question: {previous_question}"

        retrieval_k = (k or cfg.RAG_TOP_K) * 3
        # candidates = list(_nearest_chunks(linked_chunks, search_query, k))
        candidates = list(_nearest_chunks(linked_chunks, search_query, retrieval_k))
    if not candidates:
        return {"products": []}

    context = "\n\n".join(
        f"[{i}] {chunk.content}\nAvailability: {_availability(chunk.material)}"
        for i, chunk in enumerate(candidates, 1)
    )
    result_limit = k or cfg.RAG_TOP_K
    # prompt = (
    #     f"<context>\n{context}\n</context>\n\n"
    #     f"Previous question: {previous_question}\nCurrent question: {question}"
    # )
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
    if not response:
        raise InvalidProductSelection("Empty model response")
    selection = json.loads(response)
    if not isinstance(selection, list):
        raise InvalidProductSelection("Expected an array of products")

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
    if (focused and (not products or not products[0]["reason"])) or (selection and not products):
        raise InvalidProductSelection("No valid product selection")
    return {"products": products}
