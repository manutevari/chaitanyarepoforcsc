import os
import re
from html import unescape

from sentence_transformers import SentenceTransformer
import faiss

KB_DIR = "kb/docs"
EMBEDDINGS_PATH = "kb/embeddings/kb.index"
INDEX_VERSION_PATH = "kb/embeddings/kb.version"
CHUNKING_VERSION = "procedure-aware-v1"
MIN_QUERY_TERM_LENGTH = 3
BASE_QUERY_STOPWORDS = {
    "about",
    "apply",
    "can",
    "could",
    "does",
    "for",
    "from",
    "have",
    "how",
    "know",
    "tell",
    "the",
    "this",
    "what",
    "when",
    "where",
    "which",
    "with",
    "would",
    "you",
}

# Load embedding model
model = SentenceTransformer("all-MiniLM-L6-v2")

def normalize_kb_text(text):
    text = unescape(text)
    text = re.sub(r"<\s*br\s*/?\s*>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"</\s*p\s*>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<\s*p[^>]*>", "", text, flags=re.IGNORECASE)
    text = re.sub(r"</\s*h[1-6]\s*>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<\s*h[1-6][^>]*>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<\s*/?\s*strong\s*>", "", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", "\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text)
    return text.strip()


def split_sections(text):
    sections = []
    current = []

    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue

        is_heading = (
            not re.match(r"^(Step\s+\d+|\d+\s*:)", stripped, flags=re.IGNORECASE)
            and len(stripped.split()) <= 10
            and not stripped.endswith(".")
        )

        if is_heading and current:
            sections.append(" ".join(current).strip())
            current = [stripped]
        else:
            current.append(stripped)

    if current:
        sections.append(" ".join(current).strip())

    return sections


def chunk_text(text, max_tokens=450, overlap_tokens=80):
    """
    Split text into chunks while keeping procedural steps close together.
    """
    text = normalize_kb_text(text)
    chunks = []

    for section in split_sections(text):
        tokens = section.split()

        if len(tokens) <= max_tokens:
            chunks.append(section)
            continue

        start = 0
        while start < len(tokens):
            end = start + max_tokens
            chunks.append(" ".join(tokens[start:end]))

            if end >= len(tokens):
                break

            start = max(0, end - overlap_tokens)

    return chunks

def load_kb_docs():
    docs = []
    metadata = []

    for filename in os.listdir(KB_DIR):
        filepath = os.path.join(KB_DIR, filename)
        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read().strip()
            chunks = chunk_text(content)

            for i, chunk in enumerate(chunks):
                docs.append(chunk)
                metadata.append({
                    "reference": {
                        "type": "document",
                        "value": filename,
                    },
                    "chunk_id": i,
                })

    return docs, metadata

def build_kb_index():
    docs, metadata = load_kb_docs()

    # Generate embeddings
    embeddings = model.encode(docs)

    # Create FAISS index
    dimension = embeddings.shape[1]
    index = faiss.IndexFlatL2(dimension)
    index.add(embeddings)

    # Save index
    os.makedirs(os.path.dirname(EMBEDDINGS_PATH), exist_ok=True)
    faiss.write_index(index, EMBEDDINGS_PATH)
    with open(INDEX_VERSION_PATH, "w", encoding="utf-8") as f:
        f.write(CHUNKING_VERSION)

    return docs, metadata, index

def is_kb_index_stale(index):
    if not os.path.exists(INDEX_VERSION_PATH):
        return True

    with open(INDEX_VERSION_PATH, "r", encoding="utf-8") as f:
        if f.read().strip() != CHUNKING_VERSION:
            return True

    index_modified_time = os.path.getmtime(EMBEDDINGS_PATH)

    for filename in os.listdir(KB_DIR):
        filepath = os.path.join(KB_DIR, filename)
        if os.path.getmtime(filepath) > index_modified_time:
            return True

    return False

def load_kb_index():
    if not os.path.exists(EMBEDDINGS_PATH):
        return build_kb_index()

    docs, metadata = load_kb_docs()
    index = faiss.read_index(EMBEDDINGS_PATH)

    if index.ntotal != len(docs) or is_kb_index_stale(index):
        return build_kb_index()

    return docs, metadata, index


def get_query_terms(user_query, docs):
    query_terms = {
        term
        for term in re.findall(r"[a-zA-Z0-9]+", user_query.lower())
        if len(term) >= MIN_QUERY_TERM_LENGTH and term not in BASE_QUERY_STOPWORDS
    }

    if not query_terms:
        return set()

    useful_terms = set()
    doc_count = max(len(docs), 1)

    for term in query_terms:
        appearances = sum(1 for doc in docs if term in doc.lower())
        if appearances and appearances / doc_count <= 0.5:
            useful_terms.add(term)

    return useful_terms


def get_keyword_matches(user_query, docs):
    query_terms = get_query_terms(user_query, docs)
    matches = []

    for i, doc in enumerate(docs):
        doc_text = doc.lower()
        matched_terms = [term for term in query_terms if term in doc_text]

        if matched_terms:
            matches.append((i, len(matched_terms)))

    return matches


def query_kb(user_query, top_k=3):
    docs, metadata, index = load_kb_index()
    query_embedding = model.encode([user_query])
    distances, indices = index.search(query_embedding, top_k)

    result_map = {}
    for distance, i in zip(distances[0], indices[0]):
        if i == -1:
            continue

        result_map[i] = {
            "chunk": docs[i],
            "source": metadata[i]["reference"]["value"],
            "reference": metadata[i]["reference"],
            "chunk_id": metadata[i]["chunk_id"],
            "distance": float(distance),
            "keyword_score": 0,
        }

    for i, keyword_score in get_keyword_matches(user_query, docs):
        if i not in result_map:
            result_map[i] = {
                "chunk": docs[i],
                "source": metadata[i]["reference"]["value"],
                "reference": metadata[i]["reference"],
                "chunk_id": metadata[i]["chunk_id"],
                "distance": 999.0,
                "keyword_score": keyword_score,
            }
        else:
            result_map[i]["keyword_score"] = keyword_score

    results = sorted(
        result_map.values(),
        key=lambda result: (-result["keyword_score"], result["distance"]),
    )

    return results[:top_k]
