
# import argparse
# import faiss
# import numpy as np
# from pymongo import MongoClient
# from sentence_transformers import SentenceTransformer
# from sklearn.preprocessing import normalize
# from tqdm import tqdm

# MONGO_URI = "mongodb://kredmintsuper:super%40%23%241234kredmint@10.160.0.6:27017/user?authSource=admin"
# DB_NAME = "rag_db"
# COLLECTION_NAME = "your_collection"
# FAISS_INDEX = "vector.index"
# EMBEDDING_MODEL = "all-MiniLM-L6-v2"

# # 1. Connect Mongo
# def load_docs():
#     client = MongoClient(MONGO_URI)
#     collection = client[DB_NAME][COLLECTION_NAME]
#     docs = list(collection.find({}))
#     texts = []
#     for doc in docs:
#         if "text" in doc:
#             texts.append(doc["text"])
#         else:
#             texts.append(str(doc))
#     print(f"[INFO] Loaded {len(texts)} documents from MongoDB")
#     return texts

# # 2. Build embeddings
# def build_faiss():
#     texts = load_docs()
#     if not texts:
#         print("[WARN] No docs found in MongoDB!")
#         return

#     embedder = SentenceTransformer(EMBEDDING_MODEL)
#     embeddings = embedder.encode(texts, show_progress_bar=True)
#     embeddings = normalize(embeddings)  # L2 normalize for cosine similarity

#     dim = embeddings.shape[1]
#     index = faiss.IndexFlatIP(dim)  # cosine similarity
#     index.add(np.array(embeddings, dtype=np.float32))

#     faiss.write_index(index, FAISS_INDEX)
#     print(f"[INFO] Vector DB saved with {len(texts)} docs → {FAISS_INDEX}")

# # 3. Query search
# def search(query, k=3):
#     embedder = SentenceTransformer(EMBEDDING_MODEL)
#     query_vec = embedder.encode([query])
#     query_vec = normalize(query_vec)

#     index = faiss.read_index(FAISS_INDEX)
#     D, I = index.search(np.array(query_vec, dtype=np.float32), k)

#     texts = load_docs()
#     results = [(texts[i], float(D[0][j])) for j, i in enumerate(I[0])]
#     return results

# if __name__ == "__main__":
#     parser = argparse.ArgumentParser()
#     parser.add_argument("--build", action="store_true", help="Build FAISS index from MongoDB data")
#     parser.add_argument("--query", type=str, help="Search query")
#     args = parser.parse_args()

#     if args.build:
#         build_faiss()
#     elif args.query:
#         results = search(args.query)
#         print("\n🔎 Search Results:")
#         for text, score in results:
#             print(f"  [Score: {score:.4f}] {text[:200]}...")


#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# import os
# import json
# import numpy as np
# from tqdm import tqdm
# from pymongo import MongoClient
# from sentence_transformers import SentenceTransformer
# import faiss

# # -----------------------------
# # CONFIG
# # -----------------------------
# # Updated MONGO_URI with credentials and authSource
# MONGO_URI = "mongodb://kredmintsuper:super%40%23%241234kredmint@10.160.0.6:27017/user?authSource=admin"
# FAISS_INDEX_FILE = "faiss_index.bin"
# DOC_ID_FILE = "doc_ids.npy"  # FAISS index -> MongoDB _id mapping
# # A mapping to store original collection and database name for each document
# DOC_METADATA_FILE = "doc_metadata.json"
# EMBED_MODEL = "all-MiniLM-L6-v2"

# # You might want to exclude system databases or specific databases/collections
# # that don't contain data you want to vectorize.
# EXCLUDE_DBS = ["admin", "config", "local"] # System databases
# EXCLUDE_COLLECTIONS_PREFIX = ["system.", "fs."] # System collections like system.indexes

# # -----------------------------
# # Embedding Model
# # -----------------------------
# print("[INFO] Loading embedding model...")
# embedder = SentenceTransformer(EMBED_MODEL)
# EMBED_DIM = embedder.get_sentence_embedding_dimension()
# print(f"[INFO] Embedding dimension: {EMBED_DIM}")

# # -----------------------------
# # Load documents from MongoDB (Enhanced to load from all accessible collections)
# # -----------------------------
# def load_all_docs():
#     """
#     Connects to MongoDB and loads documents from all accessible non-system databases and collections.
#     Each document is serialized to a string for embedding.
#     """
#     client = MongoClient(MONGO_URI)
    
#     docs = []
#     doc_metadata = [] # To store db_name, collection_name for each doc
    
#     # Get a list of all database names
#     db_names = client.list_database_names()

#     print(f"[INFO] Found databases: {db_names}")

#     for db_name in tqdm(db_names, desc="Processing Databases"):
#         if db_name in EXCLUDE_DBS:
#             print(f"    [SKIP] Skipping excluded database: {db_name}")
#             continue

#         try:
#             db = client[db_name]
#             # Get a list of all collection names in the current database
#             collection_names = db.list_collection_names()
#             print(f"    [INFO] Found collections in '{db_name}': {collection_names}")

#             for coll_name in tqdm(collection_names, desc=f"  Processing Collections in {db_name}"):
#                 if any(coll_name.startswith(prefix) for prefix in EXCLUDE_COLLECTIONS_PREFIX):
#                     print(f"        [SKIP] Skipping excluded collection: {coll_name}")
#                     continue
                
#                 # Check if the collection is empty before trying to find documents
#                 if db[coll_name].estimated_document_count() == 0:
#                     print(f"        [INFO] Collection '{db_name}.{coll_name}' is empty. Skipping.")
#                     continue

#                 try:
#                     coll = db[coll_name]
#                     for doc in coll.find({}):
#                         # Serialize doc to string for embedding
#                         # default=str handles ObjectId and other non-JSON serializable types
#                         text = json.dumps(doc, default=str) 
#                         docs.append({
#                             "_id": str(doc["_id"]),
#                             "text": text
#                         })
#                         # Store metadata to map back to original source
#                         doc_metadata.append({
#                             "db_name": db_name,
#                             "coll_name": coll_name,
#                             "_id": str(doc["_id"])
#                         })
#                 except Exception as e:
#                     print(f"        [ERROR] Could not process collection {db_name}.{coll_name}: {e}")
#                     continue
#         except Exception as e:
#             print(f"    [ERROR] Could not access database {db_name}: {e}")
#             continue
            
#     client.close()
#     return docs, doc_metadata

# # -----------------------------
# # Build FAISS + Mongo mapping
# # -----------------------------
# def build_vector_store():
#     """
#     Builds the FAISS index and the mapping of FAISS indices to MongoDB _ids
#     along with their original database and collection names.
#     """
#     docs, doc_metadata = load_all_docs()
#     if not docs:
#         print("[WARN] No documents found across all accessible databases/collections!")
#         return

#     index = faiss.IndexFlatL2(EMBED_DIM)
#     doc_ids = [] # List of MongoDB _ids corresponding to FAISS indices

#     for i, doc in enumerate(tqdm(docs, desc="Embedding docs")):
#         vec = embedder.encode([doc["text"]], show_progress_bar=False)
#         vec = np.array(vec).astype("float32")
#         index.add(vec)
#         doc_ids.append(doc["_id"]) # Store the original MongoDB _id

#     faiss.write_index(index, FAISS_INDEX_FILE)
#     np.save(DOC_ID_FILE, np.array(doc_ids))
    
#     # Save the full metadata including db_name and coll_name
#     with open(DOC_METADATA_FILE, 'w') as f:
#         json.dump(doc_metadata, f, indent=4)

#     print(f"[DONE] Indexed {len(docs)} docs from all accessible sources.")
#     print(f"FAISS index saved to {FAISS_INDEX_FILE}")
#     print(f"Document ID mapping saved to {DOC_ID_FILE}")
#     print(f"Document metadata saved to {DOC_METADATA_FILE}")


# # -----------------------------
# # Search FAISS + retrieve Mongo docs (Enhanced to use metadata)
# # -----------------------------
# def search(query, k=5):
#     """
#     Searches the FAISS index for the most similar documents and retrieves
#     their full content from the original MongoDB database/collection.
#     """
#     if not (os.path.exists(FAISS_INDEX_FILE) and 
#             os.path.exists(DOC_ID_FILE) and 
#             os.path.exists(DOC_METADATA_FILE)):
#         print("[ERR] FAISS index, doc ID mapping, or metadata not found. Run build first.")
#         return []

#     # Load FAISS + doc_ids mapping + metadata
#     index = faiss.read_index(FAISS_INDEX_FILE)
#     doc_ids = np.load(DOC_ID_FILE, allow_pickle=True)
#     with open(DOC_METADATA_FILE, 'r') as f:
#         doc_metadata = json.load(f)
    
#     # Create a quick lookup for metadata by _id
#     metadata_lookup = {item["_id"]: item for item in doc_metadata}

#     # Encode query
#     q_vec = embedder.encode([query], show_progress_bar=False).astype("float32")
#     D, I = index.search(q_vec, k) # D: distances, I: original indices in FAISS

#     client = MongoClient(MONGO_URI)
#     results = []

#     for idx, score in zip(I[0], D[0]):
#         # Ensure the index is within bounds of doc_ids
#         if idx >= len(doc_ids) or idx < 0:
#             print(f"[WARN] FAISS index {idx} out of bounds for doc_ids array. Skipping.")
#             continue

#         doc_mongo_id = doc_ids[idx] # Get the original MongoDB _id
        
#         # Retrieve db_name and coll_name from metadata using the MongoDB _id
#         meta = metadata_lookup.get(doc_mongo_id)
#         if not meta:
#             print(f"[WARN] Metadata not found for _id: {doc_mongo_id}. Skipping.")
#             continue

#         db_name = meta["db_name"]
#         coll_name = meta["coll_name"]

#         try:
#             db = client[db_name]
#             coll = db[coll_name]
#             doc = coll.find_one({"_id": doc_mongo_id})
#             if doc:
#                 results.append({
#                     "_id": str(doc["_id"]),
#                     "db_name": db_name,
#                     "coll_name": coll_name,
#                     "score": float(score),
#                     "text": json.dumps(doc, default=str)[:500]  # preview first 500 chars
#                 })
#             else:
#                 print(f"[WARN] Document with _id {doc_mongo_id} not found in {db_name}.{coll_name}.")
#         except Exception as e:
#             print(f"[ERROR] Could not retrieve document {doc_mongo_id} from {db_name}.{coll_name}: {e}")
#             continue
    
#     client.close()
#     return results

# # -----------------------------
# # Example usage
# # -----------------------------
# if __name__ == "__main__":
#     import argparse
#     parser = argparse.ArgumentParser()
#     parser.add_argument("--build", action="store_true", help="Build FAISS index for all accessible data")
#     parser.add_argument("--query", type=str, help="Query text")
#     parser.add_argument("--k", type=int, default=5, help="Top-k results")
#     args = parser.parse_args()

#     if args.build:
#         build_vector_store()
#     elif args.query:
#         res = search(args.query, k=args.k)
#         if res:
#             for r in res:
#                 print(f"[{r['db_name']}.{r['coll_name']}] [{r['_id']}] (score={r['score']:.4f})")
#                 print(r["text"])
#                 print("-"*80)
#         else:
#             print("[INFO] No results found for your query.")
#     else:
#         parser.print_help()

import os
import json
import numpy as np
from tqdm import tqdm
from pymongo import MongoClient
from sentence_transformers import SentenceTransformer
import faiss

# -----------------------------
# CONFIG
# -----------------------------
# Corrected MONGO_URI with the right IP address (removed extra '0.')
MONGO_URI = "mongodb://kredmintsuper:super%40%23%241234kredmint@10.160.0.6:27017/user?authSource=admin&socketTimeoutMS=300000&connectTimeoutMS=300000&serverSelectionTimeoutMS=300000"
FAISS_INDEX_FILE = "faiss_index.bin"
DOC_ID_FILE = "doc_ids.npy"  # FAISS index -> MongoDB _id mapping
# A mapping to store original collection and database name for each document
DOC_METADATA_FILE = "doc_metadata.json"
EMBED_MODEL = "all-MiniLM-L6-v2"

# You might want to exclude system databases or specific databases/collections
# that don't contain data you want to vectorize.
EXCLUDE_DBS = ["admin", "config", "local", "test", "Kred-dev"] 
EXCLUDE_COLLECTIONS_PREFIX = ["system.", "fs."] 
EMBEDDING_BATCH_SIZE = 64 

# -----------------------------
# Embedding Model
# -----------------------------
print("[INFO] Loading embedding model...")
embedder = SentenceTransformer(EMBED_MODEL)
EMBED_DIM = embedder.get_sentence_embedding_dimension()
print(f"[INFO] Embedding dimension: {EMBED_DIM}")

# -----------------------------
# Load documents from MongoDB (Now a generator function for efficiency)
# -----------------------------
def document_generator():
    """
    Connects to MongoDB and yields documents from all accessible non-system databases and collections.
    Each yielded item is a tuple: (serialized_doc_text, doc_mongodb_id, db_name, coll_name).
    This avoids loading all documents into memory at once.
    """
    client = MongoClient(MONGO_URI, datetime_conversion='DATETIME_AUTO')
    
    db_names = client.list_database_names()
    print(f"[INFO] Found databases: {db_names}")

    for db_name in db_names:
        if db_name in EXCLUDE_DBS:
            print(f"    [SKIP] Skipping excluded database: {db_name}")
            continue

        try:
            db = client[db_name]
            collection_names = db.list_collection_names()
            print(f"    [INFO] Found collections in '{db_name}': {collection_names}")

            for coll_name in collection_names:
                if any(coll_name.startswith(prefix) for prefix in EXCLUDE_COLLECTIONS_PREFIX):
                    print(f"        [SKIP] Skipping excluded collection: {coll_name}")
                    continue
                
                try:
                    if db[coll_name].estimated_document_count() == 0:
                        print(f"        [INFO] Collection '{db_name}.{coll_name}' is empty. Skipping.")
                        continue

                    coll = db[coll_name]
                    cursor = coll.find({})
                    print(f"        [INFO] Processing documents in {db_name}.{coll_name}...")
                    for doc in cursor:
                        text = json.dumps(doc, default=str) 
                        yield (text, str(doc["_id"]), db_name, coll_name)
                except Exception as e:
                    print(f"        [ERROR] Could not process collection {db_name}.{coll_name}: {e}")
                    continue
        except Exception as e:
            print(f"    [ERROR] Could not access database {db_name}: {e}")
            continue
            
    client.close() 

# -----------------------------
# Build FAISS + Mongo mapping (Consumes the generator)
# -----------------------------
def build_vector_store():
    """
    Builds the FAISS index and the mapping of FAISS indices to MongoDB _ids
    along with their original database and collection names.
    Now processes documents as a stream using the document_generator.
    """
    index = faiss.IndexFlatL2(EMBED_DIM)
    doc_ids = [] 
    doc_metadata = [] 
    
    current_batch_texts = []
    current_batch_mongo_ids = []
    current_batch_metadata_entries = []
    
    total_docs_processed = 0

    for text, mongo_id, db_name, coll_name in tqdm(document_generator(), desc="Processing documents for embedding"):
        current_batch_texts.append(text)
        current_batch_mongo_ids.append(mongo_id)
        current_batch_metadata_entries.append({
            "db_name": db_name,
            "coll_name": coll_name,
            "_id": mongo_id
        })

        if len(current_batch_texts) >= EMBEDDING_BATCH_SIZE:
            batch_vecs = embedder.encode(current_batch_texts, show_progress_bar=False)
            batch_vecs = np.array(batch_vecs).astype("float32")
            
            index.add(batch_vecs)
            doc_ids.extend(current_batch_mongo_ids)
            doc_metadata.extend(current_batch_metadata_entries)
            
            total_docs_processed += len(current_batch_texts)
            
            current_batch_texts = []
            current_batch_mongo_ids = []
            current_batch_metadata_entries = []

    if current_batch_texts:
        batch_vecs = embedder.encode(current_batch_texts, show_progress_bar=False)
        batch_vecs = np.array(batch_vecs).astype("float32")
        index.add(batch_vecs)
        doc_ids.extend(current_batch_mongo_ids)
        doc_metadata.extend(current_batch_metadata_entries)
        total_docs_processed += len(current_batch_texts)


    if not doc_ids: 
        print("[WARN] No documents found across all accessible databases/collections to index!")
        return

    faiss.write_index(index, FAISS_INDEX_FILE)
    np.save(DOC_ID_FILE, np.array(doc_ids))
    
    with open(DOC_METADATA_FILE, 'w') as f:
        json.dump(doc_metadata, f, indent=4)

    print(f"[DONE] Indexed {total_docs_processed} docs from all accessible sources.")
    print(f"FAISS index saved to {FAISS_INDEX_FILE}")
    print(f"Document ID mapping saved to {DOC_ID_FILE}")
    print(f"Document metadata saved to {DOC_METADATA_FILE}")


# -----------------------------
# Search FAISS + retrieve Mongo docs (Enhanced to use metadata)
# -----------------------------
def search(query, k=5):
    """
    Searches the FAISS index for the most similar documents and retrieves
    their full content from the original MongoDB database/collection.
    """
    if not (os.path.exists(FAISS_INDEX_FILE) and 
            os.path.exists(DOC_ID_FILE) and 
            os.path.exists(DOC_METADATA_FILE)):
        print("[ERR] FAISS index, doc ID mapping, or metadata not found. Run build first.")
        return []

    index = faiss.read_index(FAISS_INDEX_FILE)
    doc_ids = np.load(DOC_ID_FILE, allow_pickle=True)
    with open(DOC_METADATA_FILE, 'r') as f:
        doc_metadata = json.load(f)
    
    metadata_lookup = {item["_id"]: item for item in doc_metadata}

    q_vec = embedder.encode([query], show_progress_bar=False).astype("float32")
    D, I = index.search(q_vec, k) 

    client = MongoClient(MONGO_URI, datetime_conversion='DATETIME_AUTO')
    results = []

    for idx, score in zip(I[0], D[0]):
        if idx >= len(doc_ids) or idx < 0:
            print(f"[WARN] FAISS index {idx} out of bounds for doc_ids array. Skipping.")
            continue

        doc_mongo_id = doc_ids[idx] 
        
        meta = metadata_lookup.get(doc_mongo_id)
        if not meta:
            print(f"[WARN] Metadata not found for _id: {doc_mongo_id}. Skipping.")
            continue

        db_name = meta["db_name"]
        coll_name = meta["coll_name"]

        try:
            db = client[db_name]
            coll = db[coll_name]
            doc = coll.find_one({"_id": doc_mongo_id})
            if doc:
                results.append({
                    "_id": str(doc["_id"]),
                    "db_name": db_name,
                    "coll_name": coll_name,
                    "score": float(score),
                    "text": json.dumps(doc, default=str)[:500] 
                })
            else:
                print(f"[WARN] Document with _id {doc_mongo_id} not found in {db_name}.{coll_name}.")
        except Exception as e:
            print(f"[ERROR] Could not retrieve document {doc_mongo_id} from {db_name}.{coll_name}: {e}")
            continue
    
    client.close()
    return results

# -----------------------------
# Example usage
# -----------------------------
if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--build", action="store_true", help="Build FAISS index for all accessible data")
    parser.add_argument("--query", type=str, help="Query text")
    parser.add_argument("--k", type=int, default=5, help="Top-k results")
    args = parser.parse_args()

    if args.build:
        build_vector_store()
    elif args.query:
        res = search(args.query, k=args.k)
        if res:
            for r in res:
                print(f"[{r['db_name']}.{r['coll_name']}] [{r['_id']}] (score={r['score']:.4f})")
                print(r["text"])
                print("-"*80)
        else:
            print("[INFO] No results found for your query.")
    else:
        parser.print_help()




