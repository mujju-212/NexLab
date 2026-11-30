"""
RAG Embedding Helpers — generate embedding vectors for document chunks.

Primary path: Google text-embedding-004 via the Google GenerativeAI SDK (if the
SDK and an API key are configured). 768-dim, matching the document's VECTOR(768).

Fallback path: a deterministic local hash-embedding (MD5 word hash projected
into a fixed dimension). Keeps RAG functional with zero API key / zero network
cost, and is what is used under SQLite or when the SDK is unavailable.

All functions are defensive — they never raise.
"""
import hashlib
import logging
import math
import os
import re
from collections import Counter

log = logging.getLogger(__name__)

_DIM = 768
FALLBACK_EMBED_MODEL = 'deterministic-md5-v1'
EMPTY_EMBED_MODEL = 'empty'

_PAGE_MARKER_RE = re.compile(r'\[\s*page\s+(\d+)\s*\]', re.IGNORECASE)
_MD_HEADING_RE = re.compile(r'^[ \t]*#{1,6}[ \t]+(.+?)[ \t]*$', re.MULTILINE)
_TOKEN_RE = re.compile(r'[a-zA-Z0-9_]+')

# Cached probe results keyed by database engine URL string.
_PGVECTOR_HNSW_CACHE: dict[str, bool] = {}


def _gemini_model_name() -> str:
    return os.environ.get('GEMINI_EMBED_MODEL', 'text-embedding-004')


def _resolve_gemini_api_key(institution_id: str | None = None) -> str | None:
    """Resolve an institution-scoped Gemini API key when configured, else env var."""
    try:
        from flask import has_app_context
        if has_app_context():
            from app.models.ai_provider import AIProviderConfig
            from app.ai.providers.crypto import decrypt_api_key

            if institution_id:
                inst_cfg = (
                    AIProviderConfig.query
                    .filter_by(
                        provider_type='gemini',
                        scope='institution',
                        institution_id=institution_id,
                        is_active=True,
                    )
                    .order_by(AIProviderConfig.priority.asc())
                    .first()
                )
                if inst_cfg and inst_cfg.api_key_encrypted:
                    key = decrypt_api_key(inst_cfg.api_key_encrypted)
                    if key:
                        return key
    except Exception as exc:
        log.debug("[rag.embed] institution provider lookup failed for %s: %s", institution_id, exc)
    return os.environ.get('GEMINI_API_KEY') or os.environ.get('GOOGLE_API_KEY')


def _gemini_embed_http(api_key: str, text: str, dim: int, model: str | None = None) -> list[float]:
    import re
    from app.ai.providers.base import get_http_client
    model_name = (model or _gemini_model_name()).strip()
    if model_name.startswith('models/'):
        model_name = model_name[len('models/'):]
    if not re.match(r'^[a-zA-Z0-9._-]+$', model_name):
        raise ValueError(f'Invalid Gemini embedding model name: {model_name}')
    url = f'https://generativelanguage.googleapis.com/v1beta/models/{model_name}:embedContent'
    payload = {
        'model': f'models/{model_name}',
        'content': {'parts': [{'text': text}]},
    }
    resp = get_http_client().post(
        url,
        headers={'Content-Type': 'application/json', 'x-goog-api-key': api_key},
        json=payload,
        timeout=15.0,
    )
    if resp.status_code != 200:
        raise RuntimeError(f'Gemini embed HTTP {resp.status_code}')
    data = resp.json() or {}
    emb = data.get('embedding') or {}
    vals = emb.get('values') if isinstance(emb, dict) else []
    vec = [float(x) for x in (vals or [])]
    if not vec:
        raise RuntimeError('Gemini embed returned empty vector')
    return vec[:dim] if len(vec) >= dim else vec + [0.0] * (dim - len(vec))


def _embed_local(text: str, dim: int) -> list[float]:
    """Deterministic local fallback: hashed bag-of-words into `dim` buckets."""
    vec = [0.0] * dim
    for tok in (text or '').lower().split():
        h = int(hashlib.md5(tok.encode('utf-8')).hexdigest(), 16)
        for k in range(2):
            vec[(h >> (k * 16)) % dim] += 1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def get_embedding_with_meta(
    text: str,
    dim: int = None,
    institution_id: str = None,
) -> tuple[list[float], str, bool]:
    """Return `(vector, embedding_model, is_fallback)` for `text`. Never raises."""
    dim = dim or _DIM
    if not (text or '').strip():
        return [0.0] * dim, EMPTY_EMBED_MODEL, True

    # Respect AI kill switches and approved provider allowlist before calling external API
    try:
        from flask import has_app_context
        if has_app_context():
            from app.models.institution import PlatformConfig
            if str(PlatformConfig.get('ai_enabled', 'true')).lower() == 'false':
                return _embed_local(text, dim), FALLBACK_EMBED_MODEL, True
            if institution_id:
                from app.models.ai_usage import AIPolicy
                pol = AIPolicy.query.filter_by(institution_id=institution_id).first()
                if pol is not None and not pol.ai_enabled_global:
                    return _embed_local(text, dim), FALLBACK_EMBED_MODEL, True
    except Exception as exc:
        log.warning("[rag.embed] policy check failed for institution=%s: %s", institution_id, exc)
        return _embed_local(text, dim), FALLBACK_EMBED_MODEL, True

    allowed = {
        p.strip().lower()
        for p in os.environ.get('AI_APPROVED_PROVIDERS', 'groq,deepseek,openrouter,gemini').split(',')
        if p.strip()
    }
    if 'gemini' not in allowed:
        return _embed_local(text, dim), FALLBACK_EMBED_MODEL, True

    try:
        api_key = _resolve_gemini_api_key(institution_id)
        if api_key:
            model = _gemini_model_name()
            vec = _normalise(_gemini_embed_http(api_key, text, dim, model=model))
            return vec, model, False
    except Exception as exc:  # pragma: no cover — HTTP failure is non-fatal
        log.warning("[rag.embed] gemini embedding unavailable (institution=%s): %s", institution_id, exc)
    return _embed_local(text, dim), FALLBACK_EMBED_MODEL, True


def get_embedding(
    text: str,
    dim: int = None,
    institution_id: str = None,
    return_meta: bool = False,
) -> list[float] | tuple[list[float], str, bool]:
    """Return a float vector of length `dim` for `text` (or `(vec, model, is_fallback)` when return_meta=True)."""
    vec, model, is_fallback = get_embedding_with_meta(text, dim=dim, institution_id=institution_id)
    if return_meta:
        return vec, model, is_fallback
    return vec


def embed_chunks_with_meta(
    texts: list[str],
    dim: int = None,
    institution_id: str = None,
) -> list[tuple[list[float], str, bool]]:
    return [get_embedding_with_meta(t, dim=dim, institution_id=institution_id) for t in texts]


def embed_chunks(
    texts: list[str],
    dim: int = None,
    institution_id: str = None,
    return_meta: bool = False,
) -> list[list[float]] | list[tuple[list[float], str, bool]]:
    return [get_embedding(t, dim=dim, institution_id=institution_id, return_meta=return_meta) for t in texts]


def cosine_sim(a, b) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(y * y for y in b)) or 1.0
    return dot / (na * nb)


def _normalise(v: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / norm for x in v]


# ---------------------------------------------------------------------------
# Chunk citation metadata extraction & indexing helper
# ---------------------------------------------------------------------------

def extract_chunk_metadata(
    text: str,
    page_number: int | None = None,
    section_title: str | None = None,
) -> tuple[int | None, str | None]:
    """Preserve explicit page_number/section_title, or extract from [Page N] / ## Heading markers."""
    raw = text or ''
    resolved_page = page_number
    if resolved_page is None:
        m_page = _PAGE_MARKER_RE.search(raw)
        if m_page:
            try:
                resolved_page = int(m_page.group(1))
            except (TypeError, ValueError):
                resolved_page = None

    resolved_section = section_title
    if not resolved_section:
        m_head = _MD_HEADING_RE.search(raw)
        if m_head:
            heading = m_head.group(1).strip()
            if heading:
                resolved_section = heading[:200]
    elif len(resolved_section) > 200:
        resolved_section = resolved_section[:200]

    return resolved_page, resolved_section


def prepare_chunks_for_indexing(
    chunks: list[dict | str],
    dim: int = None,
    institution_id: str = None,
) -> list[dict]:
    """Prepare raw text chunks or dicts with embeddings and extracted page_number/section_title."""
    prepared: list[dict] = []
    current_page: int | None = None
    current_section: str | None = None

    for idx, item in enumerate(chunks or []):
        if isinstance(item, dict):
            text = item.get('text', '') or ''
            explicit_page = item.get('page_number')
            if explicit_page is None:
                explicit_page = item.get('page')
            explicit_section = item.get('section_title')
            chunk_id = item.get('chunk_id') or f'chunk_{idx}'
        else:
            text = str(item or '')
            explicit_page = None
            explicit_section = None
            chunk_id = f'chunk_{idx}'

        page_num, sec_title = extract_chunk_metadata(
            text,
            page_number=explicit_page,
            section_title=explicit_section,
        )
        # Carry forward active marker state across sequential chunks when omitted.
        if page_num is not None:
            current_page = page_num
        elif explicit_page is None:
            page_num = current_page

        if sec_title is not None:
            current_section = sec_title
        elif explicit_section is None:
            sec_title = current_section

        vec, model, is_fallback = get_embedding_with_meta(
            text,
            dim=dim,
            institution_id=institution_id,
        )
        prepared.append({
            'chunk_index': idx,
            'chunk_id': chunk_id,
            'text': text,
            'page': page_num,
            'page_number': page_num,
            'section_title': sec_title,
            'embedding': vec,
            'embedding_model': model,
            'is_fallback': bool(is_fallback),
        })
    return prepared


# ---------------------------------------------------------------------------
# Dependency-free Okapi BM25 & Reciprocal Rank Fusion (RRF)
# ---------------------------------------------------------------------------

def _tokenize(text: str) -> list[str]:
    """Lowercase tokenizer preserving technical identifiers, error codes, and underscores."""
    return _TOKEN_RE.findall((text or '').lower())


def _make_excerpt(text: str, max_len: int = 220) -> str:
    """Return a clean whitespace-collapsed snippet capped at max_len characters."""
    cleaned = ' '.join((text or '').split())
    if len(cleaned) <= max_len:
        return cleaned
    cutoff = max_len - 3
    trimmed = cleaned[:cutoff].rsplit(' ', 1)[0]
    if len(trimmed) < cutoff // 2:
        trimmed = cleaned[:cutoff]
    return trimmed + '...'


class OkapiBM25:
    """Dependency-free Okapi BM25 scorer (k1=1.5, b=0.75)."""

    def __init__(self, corpus: list[list[str]], k1: float = 1.5, b: float = 0.75):
        self.k1 = float(k1)
        self.b = float(b)
        self.corpus_size = len(corpus)
        self.doc_freqs: list[Counter] = []
        self.doc_lens: list[int] = []
        self.idf: dict[str, float] = {}

        df_counts: dict[str, int] = {}
        total_len = 0
        for doc_tokens in corpus:
            tf = Counter(doc_tokens)
            self.doc_freqs.append(tf)
            dlen = len(doc_tokens)
            self.doc_lens.append(dlen)
            total_len += dlen
            for term in tf:
                df_counts[term] = df_counts.get(term, 0) + 1

        self.avgdl = (total_len / self.corpus_size) if self.corpus_size else 0.0
        for term, df in df_counts.items():
            # Non-negative Okapi IDF smoothing so small corpora still reward exact matches.
            self.idf[term] = math.log((self.corpus_size - df + 0.5) / (df + 0.5) + 1.0)

    def score(self, query_tokens: list[str], doc_idx: int) -> float:
        if not query_tokens or doc_idx < 0 or doc_idx >= self.corpus_size:
            return 0.0
        tf = self.doc_freqs[doc_idx]
        dlen = self.doc_lens[doc_idx]
        avgdl = self.avgdl or 1.0
        norm_factor = self.k1 * (1.0 - self.b + self.b * (dlen / avgdl))
        total = 0.0
        for term in query_tokens:
            freq = tf.get(term, 0)
            if freq <= 0:
                continue
            idf = self.idf.get(term, 0.0)
            total += idf * ((freq * (self.k1 + 1.0)) / (freq + norm_factor))
        return total

    def score_all(self, query_tokens: list[str]) -> list[float]:
        return [self.score(query_tokens, i) for i in range(self.corpus_size)]


def rrf_fuse(
    semantic_ranks: dict,
    bm25_ranks: dict,
    w_sem: float = 0.5,
    w_bm25: float = 0.5,
    k: int = 60,
) -> dict:
    """Combine 1-based semantic and BM25 rank maps via Reciprocal Rank Fusion."""
    all_keys = set(semantic_ranks.keys()) | set(bm25_ranks.keys())
    fused = {}
    for key in all_keys:
        score = 0.0
        if key in semantic_ranks:
            score += w_sem / (k + semantic_ranks[key])
        if key in bm25_ranks:
            score += w_bm25 / (k + bm25_ranks[key])
        fused[key] = score
    return fused


# ---------------------------------------------------------------------------
# Vector-space isolation & pgvector HNSW dual backend probe
# ---------------------------------------------------------------------------

def _is_vector_space_compatible(
    chunk_model: str | None,
    chunk_is_fallback: bool | None,
    query_model: str | None,
    query_is_fallback: bool,
) -> bool:
    """Ensure semantic cosine comparisons never mix incompatible embedding spaces."""
    if bool(chunk_is_fallback) != bool(query_is_fallback):
        return False
    if chunk_model and query_model and chunk_model != query_model:
        return False
    return True


def _reset_pgvector_probe_cache() -> None:
    """Clear the cached pgvector HNSW availability probe (useful in tests)."""
    _PGVECTOR_HNSW_CACHE.clear()


def _probe_pgvector_hnsw(db_obj=None) -> bool:
    """Safely check once per engine whether PostgreSQL pgvector + HNSW index is available."""
    try:
        if db_obj is None:
            from app.extensions import db as db_obj
        engine = db_obj.engine
        if getattr(engine.dialect, 'name', '') != 'postgresql':
            return False
        cache_key = str(getattr(engine, 'url', 'postgresql'))
        if cache_key in _PGVECTOR_HNSW_CACHE:
            return _PGVECTOR_HNSW_CACHE[cache_key]

        from sqlalchemy import text as _sql_text
        has_pgvector_hnsw = False
        with engine.connect() as conn:
            ext_row = conn.execute(
                _sql_text("SELECT 1 FROM pg_extension WHERE extname = 'vector' LIMIT 1")
            ).first()
            if ext_row:
                idx_row = conn.execute(
                    _sql_text(
                        "SELECT 1 FROM pg_indexes "
                        "WHERE tablename = 'ai_document_chunks' "
                        "AND indexdef ILIKE '%using hnsw%' LIMIT 1"
                    )
                ).first()
                has_pgvector_hnsw = idx_row is not None
        _PGVECTOR_HNSW_CACHE[cache_key] = has_pgvector_hnsw
        return has_pgvector_hnsw
    except Exception as exc:
        log.debug("[rag.hybrid] pgvector HNSW probe returned False: %s", exc)
        return False


def _get_field(obj, key, default=None):
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _vector_to_list(emb) -> list[float] | None:
    if emb is None:
        return None
    if isinstance(emb, list):
        return emb
    if hasattr(emb, 'tolist'):
        return emb.tolist()
    try:
        return list(emb)
    except Exception:
        return None


def _pgvector_literal(vec: list[float]) -> str:
    return '[' + ','.join(f'{float(x):.8f}' for x in vec) + ']'


def hybrid_search_chunks(
    query: str,
    *,
    institution_id: str | None = None,
    scope_type: str | None = None,
    scope_id: str | None = None,
    doc_ids: list[str] | None = None,
    doc_titles: dict[str, str] | None = None,
    top_k: int = 5,
    w_sem: float = 0.5,
    w_bm25: float = 0.5,
    rrf_k: int = 60,
    candidate_limit: int = 500,
    chunks: list | None = None,
    dim: int | None = None,
) -> list[dict]:
    """Hybrid BM25 + semantic retrieval with Reciprocal Rank Fusion (RRF).

    Strictly enforces tenant/scope isolation (institution_id, scope_type, scope_id)
    and embedding vector-space isolation (embedding_model, is_fallback). Uses native
    pgvector `<=>` cosine distance when available on PostgreSQL with an HNSW index,
    otherwise falls back seamlessly to in-process cosine + Okapi BM25 RRF.
    """
    if not (query or '').strip() or top_k <= 0:
        return []

    query_emb, query_model, query_is_fallback = get_embedding_with_meta(
        query,
        dim=dim,
        institution_id=institution_id,
    )
    query_tokens = _tokenize(query)
    titles = doc_titles or {}
    retrieval_mode = 'hybrid_bm25_semantic'

    candidate_rows: list = []
    sem_scores: dict[str, float] = {}

    if chunks is not None:
        # In-memory / unit-test mode: apply strict tenant/scope isolation filtering.
        allowed_doc_ids = set(doc_ids) if doc_ids is not None else None
        for ch in chunks:
            ch_inst = _get_field(ch, 'institution_id')
            if ch_inst != institution_id:
                continue
            if scope_type is not None and (_get_field(ch, 'scope_type') or 'institution') != scope_type:
                continue
            if scope_id is not None and _get_field(ch, 'scope_id') != scope_id:
                continue
            ch_doc_id = _get_field(ch, 'document_id') or _get_field(ch, 'doc_id')
            if allowed_doc_ids is not None and ch_doc_id not in allowed_doc_ids:
                continue
            candidate_rows.append(ch)
    else:
        try:
            from app.extensions import db
            from app.models.ai_documents import DocumentChunk

            base_filters = []
            if institution_id is not None:
                base_filters.append(DocumentChunk.institution_id == institution_id)
            else:
                base_filters.append(DocumentChunk.institution_id.is_(None))
            if scope_type is not None:
                base_filters.append(DocumentChunk.scope_type == scope_type)
            if scope_id is not None:
                base_filters.append(DocumentChunk.scope_id == scope_id)
            if doc_ids is not None:
                if not doc_ids:
                    return []
                base_filters.append(DocumentChunk.document_id.in_(doc_ids))

            candidate_rows = (
                DocumentChunk.query
                .filter(*base_filters)
                .order_by(DocumentChunk.created_at.desc(), DocumentChunk.id.desc())
                .limit(candidate_limit)
                .all()
            )

            if candidate_rows and _probe_pgvector_hnsw(db):
                try:
                    from sqlalchemy import text as _sql_text
                    sql_clauses = ['embedding IS NOT NULL', 'is_fallback = :is_fallback']
                    params: dict = {
                        'qvec': _pgvector_literal(query_emb),
                        'is_fallback': bool(query_is_fallback),
                        'lim': max(top_k * 5, 25),
                    }
                    if query_model:
                        sql_clauses.append('(embedding_model = :model OR embedding_model IS NULL)')
                        params['model'] = query_model
                    if institution_id is not None:
                        sql_clauses.append('institution_id = :institution_id')
                        params['institution_id'] = institution_id
                    else:
                        sql_clauses.append('institution_id IS NULL')
                    if scope_type is not None:
                        sql_clauses.append('scope_type = :scope_type')
                        params['scope_type'] = scope_type
                    if scope_id is not None:
                        sql_clauses.append('scope_id = :scope_id')
                        params['scope_id'] = scope_id
                    if doc_ids is not None:
                        placeholders = []
                        for i, did in enumerate(doc_ids):
                            pk = f'doc_id_{i}'
                            placeholders.append(f':{pk}')
                            params[pk] = did
                        sql_clauses.append(f"document_id IN ({', '.join(placeholders)})")

                    where_sql = ' AND '.join(sql_clauses)
                    sql = _sql_text(
                        f"SELECT id, chunk_id, (embedding <=> CAST(:qvec AS vector)) AS dist "
                        f"FROM ai_document_chunks WHERE {where_sql} "
                        f"ORDER BY embedding <=> CAST(:qvec AS vector) ASC LIMIT :lim"
                    )
                    rows = db.session.execute(sql, params).fetchall()
                    for row in rows:
                        key = str(row[0] or row[1])
                        dist = float(row[2] if row[2] is not None else 1.0)
                        sem_scores[key] = max(0.0, 1.0 - dist)
                    retrieval_mode = 'hybrid_pgvector_bm25'
                except Exception as exc:
                    log.debug("[rag.hybrid] pgvector query failed, falling back to in-process cosine: %s", exc)
                    sem_scores.clear()
                    retrieval_mode = 'hybrid_bm25_semantic'
        except Exception as exc:
            log.warning("[rag.hybrid] chunk query failed: %s", exc)
            return []

    if not candidate_rows:
        return []

    # Map each candidate row to a stable unique key for ranking.
    keyed_rows: dict[str, object] = {}
    corpus_tokens: list[list[str]] = []
    keys_order: list[str] = []

    for idx, ch in enumerate(candidate_rows):
        key = str(_get_field(ch, 'id') or _get_field(ch, 'chunk_id') or idx)
        keyed_rows[key] = ch
        keys_order.append(key)
        corpus_tokens.append(_tokenize(_get_field(ch, 'text', '')))

    # Semantic scores via in-process cosine when pgvector backend was not used.
    if retrieval_mode != 'hybrid_pgvector_bm25':
        for key in keys_order:
            ch = keyed_rows[key]
            ch_model = _get_field(ch, 'embedding_model')
            ch_fallback = _get_field(ch, 'is_fallback', False)
            if not _is_vector_space_compatible(ch_model, ch_fallback, query_model, query_is_fallback):
                continue
            emb = _vector_to_list(_get_field(ch, 'embedding'))
            if not emb:
                continue
            sim = cosine_sim(emb, query_emb)
            if sim > 0.0:
                sem_scores[key] = float(sim)

    # Okapi BM25 scores over all tenant/scope-isolated candidate texts.
    bm25 = OkapiBM25(corpus_tokens, k1=1.5, b=0.75)
    raw_bm25 = bm25.score_all(query_tokens)
    bm25_scores: dict[str, float] = {
        keys_order[i]: float(raw_bm25[i])
        for i in range(len(keys_order))
        if raw_bm25[i] > 0.0
    }

    # Build 1-based rank maps for RRF.
    sem_ranked = sorted(sem_scores.items(), key=lambda kv: kv[1], reverse=True)
    bm25_ranked = sorted(bm25_scores.items(), key=lambda kv: kv[1], reverse=True)
    sem_ranks = {k: rank for rank, (k, _) in enumerate(sem_ranked, start=1)}
    bm25_ranks = {k: rank for rank, (k, _) in enumerate(bm25_ranked, start=1)}

    fused = rrf_fuse(sem_ranks, bm25_ranks, w_sem=w_sem, w_bm25=w_bm25, k=rrf_k)
    if not fused:
        return []

    ordered_keys = sorted(
        fused.keys(),
        key=lambda k: (fused[k], sem_scores.get(k, 0.0), bm25_scores.get(k, 0.0)),
        reverse=True,
    )[:top_k]

    # Batch-resolve missing document filenames from InstitutionDocument when doc_titles not supplied
    missing_doc_ids = {
        (_get_field(keyed_rows[k], 'document_id') or _get_field(keyed_rows[k], 'doc_id'))
        for k in ordered_keys
    }
    missing_doc_ids = {d for d in missing_doc_ids if d and d not in titles}
    if missing_doc_ids:
        try:
            from app.models.admin_copilot import InstitutionDocument
            for doc_id_val, fname in (
                db.session.query(InstitutionDocument.id, InstitutionDocument.filename)
                .filter(InstitutionDocument.id.in_(list(missing_doc_ids)))
                .all()
            ):
                if fname:
                    titles[doc_id_val] = fname
        except Exception:
            pass

    results: list[dict] = []
    for key in ordered_keys:
        ch = keyed_rows[key]
        text = _get_field(ch, 'text', '') or ''
        doc_id = _get_field(ch, 'document_id') or _get_field(ch, 'doc_id')
        doc_title = (
            titles.get(doc_id)
            or _get_field(ch, 'doc_title')
            or _get_field(ch, 'filename')
            or 'document'
        )
        raw_page = _get_field(ch, 'page_number')
        if raw_page is None:
            raw_page = _get_field(ch, 'page')
        section_title = _get_field(ch, 'section_title')
        if raw_page is None or not section_title:
            extracted_page, extracted_section = extract_chunk_metadata(
                text,
                page_number=raw_page,
                section_title=section_title,
            )
            if raw_page is None:
                raw_page = extracted_page
            if not section_title:
                section_title = extracted_section

        sem_s = round(float(sem_scores.get(key, 0.0)), 6)
        bm25_s = round(float(bm25_scores.get(key, 0.0)), 6)
        rrf_s = round(float(fused[key]), 6)

        results.append({
            'doc_id': doc_id,
            'doc_title': doc_title,
            'page_number': raw_page,
            'section_title': section_title,
            'excerpt': _make_excerpt(text, max_len=220),
            'score': rrf_s,
            'bm25_score': bm25_s,
            'semantic_score': sem_s,
            'retrieval_mode': retrieval_mode,
            # Backward-compatible keys for existing callers.
            'chunk_id': _get_field(ch, 'chunk_id') or key,
            'text': text,
            'page': raw_page,
            'filename': doc_title,
            'similarity_score': sem_s,
        })

    return results