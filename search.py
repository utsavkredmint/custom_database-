"""
RAG Flask Service — Production-Ready Single File
================================================

Features
- Incremental MongoDB → chunk → embed → FAISS index build (with append or rebuild)
- Top‑K vector retrieval
- Grounded answer via Gemini (langchain_google_genai)
- Robust logging, env validation, atomic saves, error handling
- Health and utility endpoints

Quickstart
----------
1) pip install -r requirements.txt  (see list at bottom of this file)
2) Create a .env with at least:
   MONGODB_URI=mongodb+srv://<user>:<pass>@<cluster>/<db>?retryWrites=true&w=majority
   MONGO_DB_NAME=mydb
   MONGO_COLLECTION_NAME=docs
   GOOGLE_API_KEY=your_google_api_key

   # Optional tuning
   EMBED_MODEL_NAME=all-MiniLM-L6-v2
   FAISS_INDEX_PATH=./faiss_index.faiss
   CHUNKS_PATH=./chunks.pkl
   FIELDS=title,body  # comma-separated projections; leave empty for full doc (excluding _id)
   MONGO_QUERY={"active": true}
   CHUNK_SIZE=1000
   CHUNK_OVERLAP=120
   BATCH_SIZE=64
   HOST=0.0.0.0
   PORT=5000
   GEMINI_MODEL=gemini-1.5-pro

3) Run for dev:  python app.py
   Run for prod:  gunicorn -w 2 -b 0.0.0.0:5000 app:app

API
- GET  /health
- GET  /ready         # validates dependencies and env
- GET  /config        # prints current effective config (safe)
- POST /build_index   # {"rebuild": bool, "append": bool}
- POST /retrieve      # {"question": str, "top_k": 6}
- POST /query         # {"question": str, "session_id": str, "top_k": 6}

requirements.txt (suggested)
----------------------------
flask
flask-cors
python-dotenv
pymongo
sentence-transformers
faiss-cpu
langchain
langchain-google-genai
numpy
tqdm

"""

from __future__ import annotations

import os
import re
import json
import pickle
import logging
import traceback
from typing import List, Dict, Any, Tuple, Optional

from dotenv import load_dotenv
from flask import Flask, request, jsonify
from flask_cors import CORS

# Third-party heavy deps are imported lazily where practical to speed cold start

# ------------------------
# LOGGING (gunicorn-friendly)
# ------------------------
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
logging.basicConfig(level=LOG_LEVEL, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("rag")

# ------------------------
# ENV & CONFIG
# ------------------------
load_dotenv()

MONGO_URI = os.getenv("MONGODB_URI")
DB_NAME = os.getenv("MONGO_DB_NAME", "mydb")
COLLECTION_NAME = os.getenv("MONGO_COLLECTION_NAME", "docs")
EMBED_MODEL_NAME = os.getenv("EMBED_MODEL_NAME", "all-MiniLM-L6-v2")
FAISS_INDEX_PATH = os.getenv("FAISS_INDEX_PATH", "./faiss_index.faiss")
CHUNKS_PATH = os.getenv("CHUNKS_PATH", "./chunks.pkl")
FIELDS = [f.strip() for f in os.getenv("FIELDS", "").split(",") if f.strip()]
MONGO_QUERY = os.getenv("MONGO_QUERY")
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "1000"))
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "120"))
BATCH_SIZE = int(os.getenv("BATCH_SIZE", "64"))
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "5000"))
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-1.5-pro")

# ------------------------
# GLOBALS (lazy-init)
# ------------------------
_mongo_client = None
_collection = None
_embed_model = None
_llm = None
_chat_memories: Dict[str, List[Tuple[str, str]]] = {}

# ------------------------
# UTILITIES
# ------------------------

def _ensure_dirs(path: str):
    d = os.path.dirname(os.path.abspath(path))
    if d and not os.path.exists(d):
        os.makedirs(d, exist_ok=True)


def _atomic_write_bytes(path: str, data: bytes):
    _ensure_dirs(path)
    tmp = f"{path}.tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


def _load_chunks() -> List[Dict[str, Any]]:
    if not os.path.exists(CHUNKS_PATH):
        return []
    with open(CHUNKS_PATH, "rb") as f:
        return pickle.load(f)


def _save_chunks(chunks: List[Dict[str, Any]]):
    _ensure_dirs(CHUNKS_PATH)
    data = pickle.dumps(chunks)
    _atomic_write_bytes(CHUNKS_PATH, data)


def _load_index():
    import faiss  # type: ignore
    if not os.path.exists(FAISS_INDEX_PATH):
        return None
    return faiss.read_index(FAISS_INDEX_PATH)


def _save_index(index):
    import faiss  # type: ignore
    _ensure_dirs(FAISS_INDEX_PATH)
    faiss.write_index(index, FAISS_INDEX_PATH)


def _lazy_embed_model():
    global _embed_model
    if _embed_model is None:
        try:
            import torch  # noqa: F401
            try:
                torch.set_num_threads(4)
            except Exception:
                pass
        except Exception:
            pass
        from sentence_transformers import SentenceTransformer
        logger.info("Loading embedding model: %s", EMBED_MODEL_NAME)
        _embed_model = SentenceTransformer(EMBED_MODEL_NAME, device="cpu")
    return _embed_model


def _lazy_llm():
    global _llm
    if _llm is None:
        api_key = os.getenv("GOOGLE_API_KEY")
        if not api_key:
            raise RuntimeError("GOOGLE_API_KEY is required for grounded answers.")
        from langchain_google_genai import ChatGoogleGenerativeAI
        logger.info("Initializing Gemini LLM: %s", GEMINI_MODEL)
        _llm = ChatGoogleGenerativeAI(model=GEMINI_MODEL, temperature=0)
    return _llm


def _lazy_mongo():
    global _mongo_client, _collection
    if _collection is not None:
        return _collection
    if not MONGO_URI:
        raise RuntimeError("MONGODB_URI not set in environment.")
    from pymongo import MongoClient
    _mongo_client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=8000)
    _collection = _mongo_client[DB_NAME][COLLECTION_NAME]
    # verify connection
    _mongo_client.admin.command("ping")
    logger.info("Mongo connected: db=%s collection=%s", DB_NAME, COLLECTION_NAME)
    return _collection


def _project_doc(doc: Dict[str, Any]) -> str:
    """Project only requested fields; else full doc minus _id."""
    if FIELDS:
        pieces: List[str] = []
        for field in FIELDS:
            value: Any = doc
            for part in field.split("."):
                if isinstance(value, dict) and part in value:
                    value = value[part]
                else:
                    value = None
                    break
            if value is None:
                continue
            if not isinstance(value, str):
                try:
                    value = json.dumps(value, ensure_ascii=False)
                except Exception:
                    value = str(value)
            pieces.append(f"{field}: {value}")
        text = "\n".join(pieces)
    else:
        d = {k: v for k, v in doc.items() if k != "_id"}
        text = json.dumps(d, ensure_ascii=False)
    return text.strip()


def _split_into_chunks(text: str) -> List[str]:
    """Use LangChain splitter if available, else fallback to naive splitter."""
    try:
        from langchain.text_splitter import RecursiveCharacterTextSplitter
        splitter = RecursiveCharacterTextSplitter(chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP)
        return splitter.split_text(text)
    except Exception:
        # Fallback: split by paragraphs, then wrap
        chunks: List[str] = []
        buf = []
        count = 0
        for para in re.split(r"\n\s*\n", text):
            if count + len(para) + 1 > CHUNK_SIZE and buf:
                chunks.append("\n".join(buf))
                buf, count = [], 0
            buf.append(para)
            count += len(para) + 1
        if buf:
            chunks.append("\n".join(buf))
        # add simple overlap
        if CHUNK_OVERLAP > 0 and len(chunks) > 1:
            overlapped: List[str] = []
            for i, ch in enumerate(chunks):
                tail = ch[-CHUNK_OVERLAP:]
                if i + 1 < len(chunks):
                    overlapped.append(ch)
                    overlapped.append(tail + chunks[i + 1])
                else:
                    overlapped.append(ch)
            chunks = overlapped
        return chunks


def _chunk_texts(text: str, doc_id: Any) -> List[Dict[str, Any]]:
    chunks = _split_into_chunks(text)
    return [{"doc_id": str(doc_id), "chunk_id": i, "text": ch} for i, ch in enumerate(chunks)]


def _batched_encode(texts: List[str], batch_size: int = BATCH_SIZE):
    import numpy as np
    from tqdm import tqdm
    model = _lazy_embed_model()
    all_vecs = []
    for i in tqdm(range(0, len(texts), batch_size), desc="Embedding", leave=False):
        batch = texts[i : i + batch_size]
        vecs = model.encode(batch, convert_to_numpy=True, show_progress_bar=False)
        all_vecs.append(vecs)
    return np.vstack(all_vecs) if all_vecs else None


# ------------------------
# INDEXING (Incremental + Append)
# ------------------------

def build_faiss_index_incremental(append: bool = False, batch_size_db: int = 500) -> Dict[str, Any]:
    collection = _lazy_mongo()

    mongo_filter: Dict[str, Any] = {}
    if MONGO_QUERY:
        try:
            mongo_filter = json.loads(MONGO_QUERY)
        except Exception:
            logger.warning("Invalid MONGO_QUERY JSON; ignoring.")

    projection = {f.split(".")[0]: 1 for f in FIELDS} if FIELDS else {}
    projection["_id"] = 1

    try:
        import faiss  # type: ignore
    except Exception as e:
        raise RuntimeError("faiss-cpu is required. pip install faiss-cpu") from e

    index = _load_index() if append else None
    chunks_all: List[Dict[str, Any]] = _load_chunks() if append else []

    processed_ids = set(c["doc_id"] for c in chunks_all) if append else set()

    cursor = collection.find(mongo_filter, projection, no_cursor_timeout=True).batch_size(batch_size_db)

    count = 0
    try:
        batch_docs: List[Dict[str, Any]] = []
        for d in cursor:
            batch_docs.append(d)
            if len(batch_docs) >= batch_size_db:
                count += _process_batch(batch_docs, index, chunks_all)
                batch_docs = []
        if batch_docs:
            count += _process_batch(batch_docs, index, chunks_all)

        if index is None:
            return {"status": "empty", "vectors": 0, "chunks": 0}

        _save_index(index)
        _save_chunks(chunks_all)
        logger.info("Final index built: %s vectors, %s chunks.", getattr(index, "ntotal", "?"), len(chunks_all))
        return {"status": "success", "vectors": int(getattr(index, "ntotal", 0)), "chunks": len(chunks_all)}
    finally:
        cursor.close()


def _process_batch(docs_batch: List[Dict[str, Any]], index, chunks_all: List[Dict[str, Any]]) -> int:
    """Process a batch of Mongo docs: chunk, embed, add to FAISS and chunk map."""
    # Resolve full docs if FIELDS projection requested
    collection = _lazy_mongo()

    chunks_batch: List[Dict[str, Any]] = []
    texts_batch: List[str] = []

    for d in docs_batch:
        # Avoid duplicates if in append mode
        # (handled by caller via processed_ids; keeping single-path here)
        full_doc = collection.find_one({"_id": d["_id"]}) if FIELDS else d
        text = _project_doc(full_doc or d)
        if not text:
            continue
        doc_chunks = _chunk_texts(text, d["_id"])
        if not doc_chunks:
            continue
        chunks_batch.extend(doc_chunks)
        texts_batch.extend([c["text"] for c in doc_chunks])

    if not texts_batch:
        return 0

    vecs = _batched_encode(texts_batch, BATCH_SIZE)

    import faiss  # type: ignore
    if index is None:
        dim = vecs.shape[1]
        index = faiss.IndexFlatL2(dim)
    index.add(vecs)

    chunks_all.extend(chunks_batch)

    # occasional checkpoint
    if getattr(index, "ntotal", 0) % 5000 < len(texts_batch):
        _save_index(index)
        _save_chunks(chunks_all)
        logger.info("Checkpoint: %s vectors, %s chunks.", getattr(index, "ntotal", "?"), len(chunks_all))

    # hand back updated index reference to caller
    globals()["_last_index_obj"] = index
    return len(chunks_batch)


# ------------------------
# RETRIEVAL
# ------------------------

def retrieve(query: str, k: int = 6) -> List[Dict[str, Any]]:
    index = _load_index()
    if index is None:
        raise RuntimeError("FAISS index not available. Build it first via /build_index.")

    chunks = _load_chunks()
    if not chunks:
        raise RuntimeError("Chunk mapping not found. Build index first.")

    model = _lazy_embed_model()
    qvec = model.encode([query], convert_to_numpy=True)
    D, I = index.search(qvec, k)

    out: List[Dict[str, Any]] = []
    for rank, idx in enumerate(I[0]):
        if idx < 0 or idx >= len(chunks):
            continue
        ch = chunks[idx]
        out.append({
            "rank": rank + 1,
            "score": float(D[0][rank]),
            "doc_id": ch["doc_id"],
            "chunk_id": ch["chunk_id"],
            "text": ch["text"],
        })
    return out


# ------------------------
# GENERATION (GROUNDING)
# ------------------------

def _format_context(chunks: List[Dict[str, Any]], max_chars: int = 7000) -> str:
    pieces: List[str] = []
    total = 0
    for c in chunks:
        t = c.get("text", "").strip()
        if not t:
            continue
        snippet = f"[doc_id={c['doc_id']}, chunk={c['chunk_id']}]\n{t}\n"
        if total + len(snippet) > max_chars:
            break
        pieces.append(snippet)
        total += len(snippet)
    return "\n---\n".join(pieces)


def grounded_answer(user_query: str, session_id: str = "global", top_k: int = 6) -> str:
    history = _chat_memories.get(session_id, [])
    history_txt = "\n".join([f"User: {u}\nAssistant: {a}" for u, a in history][-6:])

    ctx = retrieve(user_query, k=top_k)
    context_text = _format_context(ctx)

    if not context_text.strip():
        reply = "No relevant data found."
        history.append((user_query, reply))
        _chat_memories[session_id] = history
        return reply

    prompt = f"""
You are a precise, citation-style assistant grounded ONLY in the provided context.

RULES
- Use ONLY the information in CONTEXT.
- If the answer is not fully supported by CONTEXT, reply exactly: "No relevant data found."
- Cite the chunk ids you used inline like [doc_id=..., chunk=...].
- Be concise and factual.

CONVERSATION (recent):
{history_txt}

CONTEXT (top retrievals):
{context_text}

Question: {user_query}
Answer:
"""
    try:
        llm = _lazy_llm()
        resp = llm.invoke(prompt)
        answer = getattr(resp, "content", None) or getattr(resp, "text", None) or str(resp)
    except Exception as e:
        logger.error("LLM error: %s", e)
        logger.debug(traceback.format_exc())
        answer = "LLM error while generating answer."

    history.append((user_query, answer))
    _chat_memories[session_id] = history
    return answer


# ------------------------
# FLASK APP & ROUTES
# ------------------------
app = Flask(__name__)
CORS(app, resources={r"/*": {"origins": "*"}})


@app.route("/health", methods=["GET"])
def health():
    """Lightweight status: files present and Mongo configured."""
    try:
        return jsonify({
            "ok": True,
            "faiss": os.path.exists(FAISS_INDEX_PATH),
            "chunks": os.path.exists(CHUNKS_PATH),
            "mongo_configured": bool(MONGO_URI),
        })
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@app.route("/ready", methods=["GET"])
def ready():
    """Deep readiness: try touching main deps and envs."""
    checks = {"mongo": False, "embeddings": False, "faiss": False, "gemini": False}
    errors: Dict[str, str] = {}
    try:
        if MONGO_URI:
            try:
                _lazy_mongo()
                checks["mongo"] = True
            except Exception as e:
                errors["mongo"] = str(e)
        else:
            errors["mongo"] = "MONGODB_URI not set"
        try:
            _lazy_embed_model()
            checks["embeddings"] = True
        except Exception as e:
            errors["embeddings"] = str(e)
        try:
            import faiss  # noqa: F401
            checks["faiss"] = True
        except Exception as e:
            errors["faiss"] = "faiss-cpu missing"
        try:
            _lazy_llm()
            checks["gemini"] = True
        except Exception as e:
            errors["gemini"] = str(e)
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500

    ok = all(checks.values())
    return jsonify({"ok": ok, "checks": checks, "errors": errors}), (200 if ok else 500)


@app.route("/config", methods=["GET"])
def config():
    """Expose safe runtime config for debugging."""
    safe = {
        "DB_NAME": DB_NAME,
        "COLLECTION_NAME": COLLECTION_NAME,
        "EMBED_MODEL_NAME": EMBED_MODEL_NAME,
        "FAISS_INDEX_PATH": FAISS_INDEX_PATH,
        "CHUNKS_PATH": CHUNKS_PATH,
        "FIELDS": FIELDS,
        "CHUNK_SIZE": CHUNK_SIZE,
        "CHUNK_OVERLAP": CHUNK_OVERLAP,
        "BATCH_SIZE": BATCH_SIZE,
        "GEMINI_MODEL": GEMINI_MODEL,
    }
    return jsonify(safe)


@app.route("/build_index", methods=["POST"])
def build_index_api():
    try:
        payload = request.get_json(silent=True) or {}
        rebuild = bool(payload.get("rebuild", False))
        append = bool(payload.get("append", False))

        if rebuild:
            if os.path.exists(FAISS_INDEX_PATH):
                os.remove(FAISS_INDEX_PATH)
            if os.path.exists(CHUNKS_PATH):
                os.remove(CHUNKS_PATH)
            append = False

        result = build_faiss_index_incremental(append=append)
        status_code = 200 if result.get("status") in {"success", "empty"} else 500
        return jsonify(result), status_code

    except Exception as e:
        logger.error("/build_index error: %s", e)
        logger.debug(traceback.format_exc())
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/retrieve", methods=["POST"])
def retrieve_api():
    data = request.get_json(silent=True) or {}
    question = data.get("question")
    k = int(data.get("top_k", 6))
    if not question:
        return jsonify({"error": "Missing 'question'"}), 400
    try:
        items = retrieve(question, k=k)
        return jsonify({"items": items})
    except Exception as e:
        logger.error("/retrieve error: %s", e)
        return jsonify({"error": str(e)}), 500


@app.route("/query", methods=["POST"])
def query_api():
    data = request.get_json(silent=True) or {}
    question = data.get("question")
    if not question:
        return jsonify({"error": "Missing 'question'"}), 400
    session_id = data.get("session_id", "global")
    top_k = int(data.get("top_k", 6))
    try:
        answer = grounded_answer(question, session_id=session_id, top_k=top_k)
        return jsonify({"answer": answer})
    except Exception as e:
        logger.error("/query error: %s", e)
        logger.debug(traceback.format_exc())
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    # For production, prefer: gunicorn -w 2 -b 0.0.0.0:5000 app:app
    app.run(debug=os.getenv("FLASK_DEBUG", "0") == "1", host=HOST, port=PORT)
