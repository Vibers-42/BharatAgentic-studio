"""Finds the chunks that can answer a question, from the sources connected to the agent only.

Hybrid search: the question is searched two ways, by meaning (bge-m3 vectors, works across English, Telugu and
Hindi) and by its words (Postgres full-text, which catches exact names, codes and numbers such as "ORD-1002",
"MRI" or "Rs 450" that a vector can blur). The two ranked lists are merged with reciprocal rank fusion
(score = sum of 1 / (60 + rank) over the lists a chunk appears in), and the top k of the merged list are kept.

The relevance threshold still decides what reaches the model: a chunk counts when its similarity to the question
is at least RAG_MIN_SIMILARITY, or, when the words also matched, at least KEYWORD_MARGIN below it. So a keyword hit
can rescue a near miss but never brings in an unrelated chunk, and a question the documents do not cover still
gets "I don't know".

Reranking (RAG_RERANK, on by default): the merged pool is re-scored by similarity plus COVERAGE_WEIGHT times the share
of the question's words a chunk contains, and a chunk that mostly repeats one already chosen (word overlap above
DUPLICATE_OVERLAP; neighbouring chunks overlap by design) is skipped, so the top k hold more different evidence. It
only reorders and filters candidates: the relevance threshold above still decides what reaches the model."""

import logging
import re

from ..config import settings
from . import embeddings, store

log = logging.getLogger(__name__)

BROAD_K = 10          # candidates looked at for a broad question ("what is this project about?")
BROAD_MARGIN = 0.08   # extra chunks may be this much below the threshold, only once one chunk clears it
BROAD_MAX = 8         # bounded context: at most this many chunks for a broad question
POOL = 20             # how many results each search contributes before fusion
RRF_K = 60            # the usual reciprocal-rank-fusion constant
KEYWORD_MARGIN = 0.06  # a chunk whose words matched may be this much below the similarity threshold
MAX_TERMS = 12
COVERAGE_WEIGHT = 0.10
DUPLICATE_OVERLAP = 0.6

WORD = re.compile(r"[0-9A-Za-z\u0900-\u097F\u0C00-\u0C7F]+")
STOP = set("""a an and are as at be been but by can could did do does for from had has have how i if in into is it its
me my no not of on or our please should so tell than that the their them then there these they this to us was we
were what when where which who whom why will with would you your about any all also more most much some such
ki ka ke ko hai hain kya kaise kab kahan mein se aur ye wo yeh woh tho ante ela enti emiti eppudu ekkada lo ki ni
undi unnayi cheppandi cheppu gurinchi""".split())


def terms_of(question: str) -> list[str]:
    """The question's searchable words: lower-case letters and digits only (so nothing can change the full-text
    query's meaning), without common words, at most MAX_TERMS, in order."""
    out = []
    for w in WORD.findall(question.lower()):
        if (len(w) > 1 or w.isdigit()) and w not in STOP and w not in out:
            out.append(w)
    return out[:MAX_TERMS]


def fuse(vector: list[store.Chunk], keyword: list[store.Chunk]) -> list[tuple[store.Chunk, float, bool]]:
    """(chunk, fused score, matched by words) for every chunk in either list, best first."""
    scores: dict[int, float] = {}
    chunks: dict[int, store.Chunk] = {}
    by_words = {c.id for c in keyword}
    for ranked in (vector, keyword):
        for rank, c in enumerate(ranked, start=1):
            scores[c.id] = scores.get(c.id, 0.0) + 1.0 / (RRF_K + rank)
            chunks.setdefault(c.id, c)
    order = sorted(scores, key=lambda i: (-scores[i], -chunks[i].similarity))
    return [(chunks[i], scores[i], i in by_words) for i in order]


def _words(text: str) -> set[str]:
    return {w for w in WORD.findall(text.lower()) if len(w) > 1 or w.isdigit()}


def rerank(question: str, fused: list[tuple[store.Chunk, float, bool]], k: int) -> list[tuple[store.Chunk, float, bool]]:
    """Re-score by similarity + word coverage, best first, skipping near-duplicates of chosen chunks; at most k."""
    terms = set(terms_of(question))
    scored = []
    for c, score, by_words in fused:
        words = _words(c.content)
        coverage = len(terms & words) / len(terms) if terms else 0.0
        scored.append((c.similarity + COVERAGE_WEIGHT * coverage, c, score, by_words, words))
    scored.sort(key=lambda x: -x[0])
    chosen, kept_words = [], []
    for _, c, score, by_words, words in scored:
        if any(len(words & w) / max(1, min(len(words), len(w))) > DUPLICATE_OVERLAP for w in kept_words):
            continue
        chosen.append((c, score, by_words))
        kept_words.append(words)
        if len(chosen) == k:
            break
    return chosen


def _relevant(c: store.Chunk, by_words: bool, floor: float) -> bool:
    return c.similarity >= floor or (by_words and c.similarity >= floor - KEYWORD_MARGIN)


def retrieve(question: str, source_ids: list[str], scope: str = store.INLINE,
             broad: bool = False, hybrid: bool | None = None,
             rerank_on: bool | None = None) -> tuple[list[store.Chunk], list[store.Chunk]]:
    """Return (relevant chunks, all top-k candidates) from the given sources in this scope. Candidates are
    kept for the event detail, so the UI and tests can see why something was judged not relevant.

    broad: a question about a whole document needs several sections. More candidates are looked at, and once
    the best one clears the threshold (so the sources really are about this), chunks slightly below it are
    added too, at most BROAD_MAX. If nothing clears the threshold the answer is still "I don't know"."""
    if not source_ids:
        return [], []
    k = BROAD_K if broad else settings.top_k
    vec = embeddings.embed_one(question)
    hybrid = settings.hybrid_search if hybrid is None else hybrid
    if not hybrid:
        candidates = store.search(vec, source_ids, k, scope)
        relevant = [c for c in candidates if c.similarity >= settings.min_similarity]
        if broad and relevant:
            relevant = [c for c in candidates if c.similarity >= settings.min_similarity - BROAD_MARGIN][:BROAD_MAX]
        return relevant, candidates

    vector = store.search(vec, source_ids, max(k, POOL), scope)
    try:
        keyword = store.keyword_search(terms_of(question), vec, source_ids, POOL, scope)
    except Exception:  # the keyword index is a bonus: never let it break an answer
        log.exception("Keyword search failed; using vector search only")
        keyword = []
    fused = fuse(vector, keyword)
    use_rerank = settings.rerank if rerank_on is None else rerank_on
    fused = rerank(question, fused, k) if use_rerank else fused[:k]
    candidates = [c for c, _, _ in fused]
    relevant = [c for c, _, words in fused if _relevant(c, words, settings.min_similarity)]
    if broad and relevant:
        floor = settings.min_similarity - BROAD_MARGIN
        relevant = [c for c, _, words in fused if _relevant(c, words, floor)][:BROAD_MAX]
    return relevant, candidates
