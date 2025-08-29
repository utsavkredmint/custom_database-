# import pymongo
# import google.generativeai as genai
# import os
# import json
# from bson import ObjectId
# from flask import Flask, request, jsonify
# from flask_cors import CORS
# from dotenv import load_dotenv
# load_dotenv()

# # --- Flask App Initialization 
# app = Flask(__name__)
# # Enable Cross-Origin Resource Sharing to allow the frontend to call the backend
# CORS(app)

# # --- Configuration and Initialization 
# try:
#     # It's crucial that these environment variables are set before running the app.
#     genai.configure(api_key=os.environ["GOOGLE_API_KEY"])
#     MONGO_URI = os.environ.get("MONGO_URI")
#     if not MONGO_URI:
#         raise ValueError("MONGO_URI environment variable not set.")
# except (KeyError, TypeError, ValueError) as e:
#     print(f"FATAL ERROR: Configuration failed. {e}")
#     # Exit if essential configuration is missing.
#     exit()

# # --- Database & Schema Information 
# # This schema is the "brain" for the AI, telling it what your data looks like.
# DATABASE_SCHEMAS = {
#     "account": {
#         "loan": {
#             "description": "Contains information about loans taken by users.",
#             "fields": {
#                 "_id": "(String) Unique identifier for the loan (e.g., 'LNL-125').",
#                 "userId": "(String) The ID of the user associated with the loan (e.g., 'USR-2965').",
#                 "supplierName": "(String) supplier Name associated with the record (e.g., 'KREDMINT TECHNOLOGIES PRIVATE LIMITED').",
#                 "amount": "(Number) The total loan amount.",
#                 "paidAmount": "(Number) The amount of the loan that has been paid back.",
#                 "invoiceId": "(String) The invoice ID for a payment (e.g., 'IN-14556').",
#                 "status": "(String) The current status of the loan (e.g., 'ACTIVE', 'PAID').",
#                 "interestRate": "(Number) The interest rate of the loan."
#             }
#         },
#         "anchor_sub_collection": {
#             "description": "Contains detailed records of sub-transactions related to anchors.",
#             "fields": {
#                 "_id": "(String) Unique identifier for the record (e.g., 'ASC-525').",
#                 "userId": "(String) User ID associated with the record.",
#                 "name": "(String) Name associated with the record.",
#                 "invoiceId": "(String) Invoice ID.",
#                 "principalAmount": "(Number) Original loan amount.",
#                 "paidPrincipalAmount": "(Number) Amount of principal that has been paid.",
#                 "pendingPrincipalAmount": "(Number) Amount of principal still owed.",
#                 "interestRate": "(Number) The interest rate.",
#                 "interestAmount": "(Number) Total interest to be paid.",
#                 "paidInterestAmount": "(Number) Amount of interest that has been paid.",
#                 "status": "(String) Status of the record (e.g., 'COMPLETED', 'PENDING').",
#                 "date": "(Date) A date associated with the record."
#             }
#         }
#     },
#     "activity": {},
#     "lead": {}
# }

# # def get_relevant_database_and_collection(user_question):
# #     """Identifies the database and collection from the user's question."""
# #     question_lower = user_question.lower()
# #     if "account" in question_lower or "loan" in question_lower or "anchor" in question_lower:
# #         if "loan" in question_lower:
# #             return "account", "loan"
# #         if "anchor" in question_lower or "anchor_sub_collection" in question_lower:
# #             return "account", "anchor_sub_collection"
# #         return "account", None
# #     elif "activity" in question_lower:
# #         return "activity", None
# #     elif "lead" in question_lower:
# #         return "lead", None
# #     else:
# #         return None, None


# def get_relevant_database_and_collection(user_question):
#     question_lower = user_question.lower()

#     if any(term in question_lower for term in ["loan", "status", "paid amount", "amount paid", "interest", "interest paid", "loan id", "_id: lnl"]):
#         return "account", "loan"
#     if any(term in question_lower for term in ["anchor", "sub collection", "asc", "principal", "anchor_sub_collection"]):
#         return "account", "anchor_sub_collection"
#     if "activity" in question_lower:
#         return "activity", None
#     if "lead" in question_lower:
#         return "lead", None 
#     return None, None 


# def generate_mongodb_query_from_question(question, db_name, collection_name):
#     """Uses Gemini to convert a natural language question into a MongoDB query filter."""
#     schema = DATABASE_SCHEMAS.get(db_name, {}).get(collection_name)
#     if not schema:
#         return {}

#     prompt = f"""
#     You are a MongoDB expert. Your task is to convert a user's question into a MongoDB query filter document.
#     Database: '{db_name}', Collection: '{collection_name}'
#     Collection Schema: {json.dumps(schema, indent=2)}
#     User Question: "{question}"
#     Based on the user's question and the schema, generate ONLY the JSON for the MongoDB `find()` method's filter.
#     - The output must be a single, valid JSON object.
#     - If no specific filtering is needed, return an empty JSON object {{}}.
#     - For fields like 'userId' or '_id', use exact string matching.
#     - Do not include explanations, just the JSON.
#     """
#     try:
#         model = genai.GenerativeModel('gemini-2.0-flash')
#         response = model.generate_content(prompt)
#         cleaned_response = response.text.strip().replace('```json', '').replace('```', '').strip()
#         query_filter = json.loads(cleaned_response)
#         return query_filter
#     except Exception as e:
#         print(f"Error generating MongoDB query: {e}")
#         return {}

# def extract_data_from_mongodb(database_name, collection_name, query):
#     """Connects to MongoDB and executes a query, with enhanced error handling."""
#     MAX_RECORDS = 50
#     try:
#         client = pymongo.MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
#         # The ismaster command is cheap and does not require auth.
#         client.admin.command('ismaster')
#         db = client[database_name]
#         collection = db[collection_name]
#         results = list(collection.find(query).limit(MAX_RECORDS))
#         client.close()
#         # Sanitize data for JSON response
#         for doc in results:
#            for key, value in doc.items():
#             if isinstance(value, ObjectId):  
#                 doc[key] = str(value)
#         return results
#     except pymongo.errors.ConnectionFailure as e:
#         return {"error": f"Database connection failed: {e}. Please check your MONGO_URI."}
#     except Exception as e:
#         return {"error": f"An unexpected database error occurred: {e}"}

# def generate_final_answer(question, db_name, collection_name, data):
#     """Generates a natural language answer based on the fetched data."""
#     schema = DATABASE_SCHEMAS.get(db_name, {}).get(collection_name)
#     if not schema:
#         return "I cannot answer because schema information is missing for the requested collection."

#     prompt = f"""
#     You are an expert data analyst. Answer the user's question based on the provided data from a MongoDB database.
#     Database: '{db_name}', Collection: '{collection_name}'
#     User's Question: "{question}"
#     Data: {json.dumps(data, indent=2, default=str)}
#     Instructions:
#     - Provide a clear, concise answer using only the provided data.
#     - If the data is empty or contains an error message, state that no records were found or that an error occurred.
#     - If the data is insufficient, state that.
#     - Do not mention you are an AI.
#     """
#     try:
#         model = genai.GenerativeModel('gemini-2.0-flash')
#         response = model.generate_content(prompt)
#         return response.text
#     except Exception as e:
#         return f"An error occurred while generating the final answer: {e}"


# @app.route('/ask', methods=['POST'])
# def ask():
#     data = request.json
#     user_question = data.get("question", "")

#     if not user_question:
#         return jsonify({"error": "No question provided."}), 400

#     print(f"Processing question: '{user_question}'")
    
#     database_name, collection_name = get_relevant_database_and_collection(user_question)

#     if not database_name:
#         return jsonify({"answer": "I'm sorry, I could not determine the database from your question. Please be more specific."})
#     if not collection_name:
#         return jsonify({"answer": f"I understand you're asking about the '{database_name}' database, but I need a specific collection."})

#     query = generate_mongodb_query_from_question(user_question, database_name, collection_name)
#     print(f"Generated Query: {query}")

#     data = extract_data_from_mongodb(database_name, collection_name, query)
    
#     # Check if data extraction returned an error object
#     if isinstance(data, dict) and 'error' in data:
#         return jsonify({"answer": data['error']})

#     print(f"Found {len(data)} records.")

#     final_answer = generate_final_answer(user_question, database_name, collection_name, data)
   
#     #return jsonify({"response": result})
#     return jsonify({"answer": final_answer}), 200


# from flask import render_template

# @app.route('/', methods=['GET'])
# def index():
#     return render_template('index.html')


# if __name__ == '__main__':
#     # Runs the Flask app. 'debug=True' allows for hot-reloading during development.
#     app.run(host='0.0.0.0', port=5000, debug=True)

# app.py
import os
import json
import re
from datetime import datetime
from bson import ObjectId
from flask import Flask, request, jsonify, render_template
from flask_cors import CORS
from dotenv import load_dotenv
import pymongo
from pymongo import MongoClient
import google.generativeai as genai

load_dotenv()

# Configure
app = Flask(__name__)
CORS(app)

# ---- Configure Gemini + Mongo URI
try:
    genai.configure(api_key=os.environ.get("GOOGLE_API_KEY"))
except Exception as e:
    print("Warning: Gemini not configured (GEMINI API key missing or invalid).", e)

MONGO_URI = os.environ.get("MONGO_URI")
if not MONGO_URI:
    raise RuntimeError("MONGO_URI env var not set")

# single shared client (reused)
client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)

# ---- Utilities: sanitize Mongo types so they are JSON-safe
def sanitize_value(v):
    if isinstance(v, ObjectId):
        return str(v)
    if isinstance(v, datetime):
        return v.isoformat()
    if isinstance(v, dict):
        return {k: sanitize_value(val) for k, val in v.items()}
    if isinstance(v, list):
        return [sanitize_value(x) for x in v]
    return v

def sanitize_doc(doc):
    return {k: sanitize_value(v) for k, v in doc.items()}

# ---- ID extraction from human question
ID_PATTERNS = [
    re.compile(r'_id\s*[:=]\s*["\']?([A-Za-z0-9\-_]+)["\']?', re.I),
    re.compile(r'\b([A-Z]{1,5}-\d{3,})\b'),  # e.g. KM-82025190 or LNL-125
]

def extract_id_from_question(question: str):
    # try explicit _id: pattern first
    m = ID_PATTERNS[0].search(question)
    if m:
        return m.group(1).strip()
    # try fallback like KM-12345 pattern
    m = ID_PATTERNS[1].search(question)
    if m:
        return m.group(1).strip()
    # fallback: last token that has '-' and digits
    tokens = re.findall(r'[\w\-\:"]+', question)
    for t in tokens[::-1]:
        if '-' in t and any(ch.isdigit() for ch in t):
            return t.strip().strip('":')
    return None

# ---- Search across all DBs & collections for an _id
SYSTEM_DBS = {"admin", "local", "config"}

def search_mongo_by_id(target_id, max_results=20, skip_system_db=True):
    """
    Search every database and collection for target _id.
    Returns list of dicts: {database, collection, document}
    """
    results = []
    # create id variants (string and possible ObjectId)
    id_variants = [target_id]
    try:
        oid = ObjectId(target_id)
        id_variants.append(oid)
    except Exception:
        pass

    for db_name in client.list_database_names():
        if skip_system_db and db_name in SYSTEM_DBS:
            continue
        try:
            db = client[db_name]
            for coll_name in db.list_collection_names():
                try:
                    coll = db[coll_name]
                    doc = coll.find_one({"_id": {"$in": id_variants}})
                    if doc:
                        results.append({
                            "database": db_name,
                            "collection": coll_name,
                            "document": sanitize_doc(doc)
                        })
                        if len(results) >= max_results:
                            return results
                except Exception as e:
                    # permission / other errors — log & continue (don't crash)
                    print(f"Skipping {db_name}.{coll_name}: {e}")
                    continue
        except Exception as e:
            print(f"Skipping DB {db_name}: {e}")
            continue

    return results

# ---- Gemini wrapper (tries to import user gemini_routing.gemini_call if available)
try:
    from gemini_routing import gemini_call  # user provided helper
except Exception:
    def gemini_call(system_prompt, user_prompt):
        """
        Fallback simple Gemini wrapper — returns model text or None on failure.
        """
        try:
            model = genai.GenerativeModel("gemini-2.0-flash")
            # combine prompts into single message (keeps simple)
            resp = model.generate_content(f"{system_prompt}\n\n{user_prompt}")
            return resp.text.strip()
        except Exception as e:
            print("Gemini fallback call failed:", e)
            return None

# ---- Endpoint: /ask
@app.route("/ask", methods=["POST"])
def ask():
    payload = request.get_json() or {}
    question = (payload.get("question") or "").strip()
    if not question:
        return jsonify({"error": "No question provided"}), 400

    # 1) try to detect an _id in the natural text
    unique_id = extract_id_from_question(question)
    if not unique_id:
        return jsonify({"answer": "Couldn't detect an _id in your question. Please include `_id: KM-82025190` or similar."}), 200

    # 2) search all DBs/collections for that _id
    matches = search_mongo_by_id(unique_id, max_results=50, skip_system_db=True)
    if not matches:
        return jsonify({"answer": f"No document found with _id: {unique_id}"}), 200

    # 3) Prepare concise data for Gemini (limit fields/length if needed)
    prepared = []
    for m in matches:
        doc = m["document"]
        # remove extremely large fields if any (optional), here we just include doc
        prepared.append({
            "database": m["database"],
            "collection": m["collection"],
            "document": doc
        })

    # 4) Call LLM to produce a friendly human answer
    system_prompt = (
        "You are an expert data analyst. The user asked a question and we found "
        "some MongoDB documents that match. Produce a concise, factual, human-friendly "
        "answer (1-3 sentences) summarizing the key fields relevant to the user's question. "
        "Also include which database and collection each matched document came from."
    )
    user_prompt = f"User question: {question}\n\nMatches:\n{json.dumps(prepared, indent=2)}\n\nAnswer in plain English."

    llm_text = None
    try:
        llm_text = gemini_call(system_prompt, user_prompt)
    except Exception as e:
        print("gemini_call raised:", e)
        llm_text = None

    # # 5) Fallback if Gemini fails — produce a simple summary locally
    # if not llm_text:
    #     lines = []
    #     for p in prepared:
    #         doc = p["document"]
    #         # pick a few common fields if present
    #         pid = doc.get("_id", doc.get("id", ""))
    #         paid = doc.get("paidAmount", doc.get("paid_amount", "Unknown"))
    #         invoice = doc.get("invoiceId", doc.get("invoiceId", doc.get("invoiceNumber", "Unknown")))
    #         status = doc.get("status", "Unknown")
    #         lines.append(f"In DB '{p['database']}' / collection '{p['collection']}' — _id {pid}: paidAmount={paid}, invoiceId={invoice}, status={status}.")
    #     llm_text = "\n".join(lines)

    # Return both the human answer and the structured matches
    return jsonify({
        "answer": llm_text,
        "matches": prepared
    }), 200

# ---- Home
@app.route("/", methods=["GET"])
def index():
    return render_template("index.html")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
