"""RAG untuk aturan maskapai: potong dokumen, cari (kata kunci + embedding), susun sitasi.

Korpusnya kecil, jadi vektor disimpan sebagai JSON di database dan kemiripan dihitung di Python.
Jika embedding gagal, pencarian tetap jalan memakai kata kunci saja.
"""

import hashlib
import json
import logging
import math
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

POLICY_DIR = Path(__file__).with_name("policies")
EMBEDDING_MODEL = "gemini-embedding-2"
DIMENSIONS = 768
TOP_K = 3
RRF_CONSTANT = 60
STOPWORDS = set(
    "yang dan di ke dari untuk dengan atau ini itu apa apakah berapa bagaimana bisa boleh saya "
    "kalau jika ada adalah pada oleh akan tidak belum sudah kah dong ya sih mau ingin kapan".split()
)
CITATION = re.compile(r"\s*\[((?:[a-z-]+#[a-z0-9-]+)(?:\s*[,;]\s*[a-z-]+#[a-z0-9-]+)*)\]")
log = logging.getLogger("fawaz-fly")


@lru_cache
def load_chunks() -> tuple[dict, ...]:
    """Satu potongan per judul "## Judul {#id}"; source_id berbentuk dokumen#bagian."""
    chunks = []
    for path in sorted(POLICY_DIR.glob("*.md")):
        document = path.read_text(encoding="utf-8")
        name = document.splitlines()[0].lstrip("# ").strip()
        for title, anchor, text in re.findall(
            r"^## (.+?) \{#([a-z0-9-]+)\}\n(.*?)(?=^## |\Z)", document, re.M | re.S
        ):
            chunks.append(
                {
                    "source_id": f"{path.stem}#{anchor}",
                    "title": f"{name} › {title}",
                    "text": text.strip(),
                }
            )
    return tuple(chunks)


def tokens(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    words = [w[:-3] if len(w) > 5 and w.endswith("nya") else w for w in words]
    return [w for w in words if w not in STOPWORDS]


def keyword_scores(query: str, chunks) -> list[float]:
    """BM25 sederhana; judul dihitung dua kali."""
    documents = [Counter(tokens(f"{c['title']} {c['title']} {c['text']}")) for c in chunks]
    average = sum(sum(d.values()) for d in documents) / len(documents)
    scores = []
    for document in documents:
        score = 0.0
        for word in set(tokens(query)):
            containing = sum(1 for d in documents if word in d)
            if not document[word]:
                continue
            idf = math.log(1 + (len(documents) - containing + 0.5) / (containing + 0.5))
            length = 1.5 * (0.25 + 0.75 * sum(document.values()) / average)
            score += idf * document[word] * 2.5 / (document[word] + length)
        scores.append(score)
    return scores


def cosine(a: list[float], b: list[float]) -> float:
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return sum(x * y for x, y in zip(a, b)) / norm if norm else 0.0


class GeminiEmbedder:
    def __init__(self, client):
        self.client = client

    def _embed(self, texts: list[str]) -> list[list[float]]:
        from google.genai import types

        result = self.client.models.embed_content(
            model=EMBEDDING_MODEL,
            # satu Content per teks agar hasilnya satu vektor per teks
            contents=[types.Content(parts=[types.Part.from_text(text=t)]) for t in texts],
            config=types.EmbedContentConfig(output_dimensionality=DIMENSIONS),
        )
        vectors = [list(e.values) for e in result.embeddings]
        if len(vectors) != len(texts):
            raise ValueError("Jumlah embedding tidak sesuai")
        return vectors

    def documents(self, chunks) -> list[list[float]]:
        return self._embed([f"title: {c['title']} | text: {c['text']}" for c in chunks])

    def query(self, text: str) -> list[float]:
        return self._embed([f"task: search result | query: {text}"])[0]


def _fingerprint(chunk: dict) -> str:
    raw = f"{EMBEDDING_MODEL}|{DIMENSIONS}|{chunk['title']}|{chunk['text']}"
    return hashlib.sha256(raw.encode()).hexdigest()


def document_vectors(conn, embedder, chunks) -> list[list[float]]:
    """Ambil dari database; hanya potongan baru atau berubah yang di-embed ulang."""
    stored = {
        source: (digest, vector)
        for source, digest, vector in conn.execute("SELECT source_id, digest, vector FROM policy_vectors")
    }
    stale = [c for c in chunks if stored.get(c["source_id"], ("",))[0] != _fingerprint(c)]
    if stale:
        fresh = embedder.documents(stale)
        with conn:
            for chunk, vector in zip(stale, fresh):
                digest, encoded = _fingerprint(chunk), json.dumps(vector)
                conn.execute(
                    "INSERT INTO policy_vectors (source_id, digest, vector) VALUES (?, ?, ?) "
                    "ON CONFLICT (source_id) DO UPDATE SET "
                    "digest = excluded.digest, vector = excluded.vector",
                    (chunk["source_id"], digest, encoded),
                )
                stored[chunk["source_id"]] = (digest, encoded)
    return [json.loads(stored[c["source_id"]][1]) for c in chunks]


def search(conn, query: str, embedder=None, limit: int = TOP_K) -> dict:
    chunks = load_chunks()
    words = keyword_scores(query, chunks)
    rankings = [[i for i in sorted(range(len(chunks)), key=lambda i: -words[i]) if words[i] > 0]]
    mode = "keyword"
    if embedder:
        try:
            vectors = document_vectors(conn, embedder, chunks)
            target = embedder.query(query)
            similarity = [cosine(target, v) for v in vectors]
            rankings.append(sorted(range(len(chunks)), key=lambda i: -similarity[i]))
            mode = "hybrid"
        except Exception:  # kuota habis atau API bermasalah: tetap jawab dengan kata kunci
            log.warning("Embedding gagal, memakai pencarian kata kunci", exc_info=True)
    fused: dict[int, float] = {}
    for ranking in rankings:  # reciprocal rank fusion
        for position, index in enumerate(ranking):
            fused[index] = fused.get(index, 0.0) + 1 / (RRF_CONSTANT + position)
    best = sorted(fused, key=lambda i: (-fused[i], i))[:limit]
    return {"mode": mode, "results": [dict(chunks[i]) for i in best]}


def cite(text: str, trace: list) -> tuple[str, list[dict]]:
    """Ubah [dokumen#bagian] menjadi [1], [2]. Sitasi yang tidak pernah diambil dibuang."""
    retrieved = {
        r["source_id"]: r
        for item in trace
        if item["tool"] == "search_policy"
        for r in item["result"].get("results", [])
    }
    used: list[str] = []
    # Model kadang menulis "check-in#dokumen" untuk "checkin#dokumen": cocokkan tanpa tanda hubung.
    aliases = {s.replace("-", ""): s for s in retrieved}

    def replace(match: re.Match) -> str:
        numbers = []
        for written in re.split(r"\s*[,;]\s*", match.group(1)):
            source = aliases.get(written.replace("-", ""))
            if source:
                if source not in used:
                    used.append(source)
                numbers.append(str(used.index(source) + 1))
        return f" [{', '.join(numbers)}]" if numbers else ""

    cleaned = CITATION.sub(replace, text)
    return cleaned, [{"number": n, **retrieved[s]} for n, s in enumerate(used, 1)]
