from flask import Flask, request, jsonify
from flask_cors import CORS
from pymongo import MongoClient
from bson import json_util
from dotenv import load_dotenv
import os
import json
import traceback
from datetime import datetime
from gemini_routing import route_query_with_gemini

load_dotenv()

app = Flask(__name__)
CORS(app)

# MongoDB Connection
MONGO_URI = os.getenv("MONGO_URI")
client = MongoClient(MONGO_URI)

# Schema introspection

def introspect_schema():
    schema = {}
    for db_name in client.list_database_names():
        if db_name in ["admin", "local", "config"]:
            continue
        schema[db_name] = {}
        for coll_name in client[db_name].list_collection_names():
            sample = client[db_name][coll_name].find_one()
            schema[db_name][coll_name] = list(sample.keys()) if sample else []
    return schema

# Serialize Mongo results

def serialize_mongo_result(result):
    return json.loads(json_util.dumps(result))

@app.route("/ask", methods=["POST"])
def ask():
    try:
        user_question = request.json.get("question")
        print(f"Processing question: '{user_question}'")

        schema = introspect_schema()
        result = route_query_with_gemini(user_question, schema)

        if result.get("status") == "fallback":
            log_query(user_question, "fallback", result.get("message"))
            return jsonify({"response": result["message"], "fallback": True})

        database = result["database"]
        collection = result["collection"]
        query = result["query"]
        projection = result.get("projection")

        db = client[database]
        coll = db[collection]
        documents = list(coll.find(query, projection))

        if not documents:
            log_query(user_question, "not_found", f"Query: {query}")
            return jsonify({"response": "No matching documents found in the database."})

        documents_json = serialize_mongo_result(documents)

        # Use Gemini to create final human-readable response
        final_answer = generate_final_answer(user_question, database, collection, documents_json)

        log_query(user_question, "success", final_answer)
        return jsonify({"response": final_answer})

    except Exception as e:
        print("Error:", e)
        traceback.print_exc()
        log_query(user_question, "error", str(e))
        return jsonify({"response": "Sorry, something went wrong. Check the console and make sure the Python backend is running."})


def generate_final_answer(user_question, database, collection, data):
    from langchain_google_genai import ChatGoogleGenerativeAI
    from langchain_core.messages import SystemMessage, HumanMessage

    llm = ChatGoogleGenerativeAI(model="gemini-1.5-flash", temperature=1.0)

    messages = [
        SystemMessage(content=f"""
            You are a data assistant. Interpret the user's question and answer accurately using the provided data.
            Database: {database}
            Collection: {collection}
            Data: {json.dumps(data, indent=2)}
        """),
        HumanMessage(content=user_question)
    ]

    response = llm.invoke(messages)
    return response.content

# Human-in-the-loop fallback logging

def log_query(question, status, details):
    fallback_db = client["logs"]
    fallback_coll = fallback_db["query_logs"]
    fallback_coll.insert_one({
        "timestamp": datetime.utcnow(),
        "question": question,
        "status": status,
        "details": details
    })

@app.route("/fallbacks", methods=["GET"])
def view_fallbacks():
    logs = list(client["logs"]["query_logs"].find().sort("timestamp", -1).limit(100))
    return jsonify(serialize_mongo_result(logs))

@app.route("/", methods=["GET"])
def home():
    return "<h2>Hello! What would you like to know from the database?</h2>"

if __name__ == "__main__":
    app.run(debug=True)
