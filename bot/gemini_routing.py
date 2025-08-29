# import os
# import json
# from langchain_google_genai import ChatGoogleGenerativeAI
# from langchain_core.messages import HumanMessage

# # Gemini API call to get routing info
# def gemini_output(db_metadata, user_question):
#     prompt = f"""
# You are a database assistant. Based on the following database schema and question, determine:
# 1. Which database and collection to use
# 2. What MongoDB query filter to apply
# 3. What fields to return

# Schema:
# {json.dumps(db_metadata, indent=2)}

# Question:
# {user_question}

# Respond ONLY in JSON like:
# {{
#   "database": "...",
#   "collection": "...",
#   "filter": {{...}},
#   "fields_to_return": [...]
# }}
# If you cannot determine the correct database or collection, say:
# {{ "status": "fallback", "message": "Insufficient information to route the query." }}
# """

#     llm = ChatGoogleGenerativeAI(
#         model="gemini-1.5-flash",
#         temperature=1.0,
#         google_api_key=os.getenv("GOOGLE_API_KEY")
#     )

#     msg = HumanMessage(content=prompt)
#     response = llm.invoke([msg])
    
#     try:
#         parsed = json.loads(response.content)
#         return parsed
#     except Exception:
#         return {"status": "fallback", "message": "Failed to parse Gemini response."}


# # Main entry point for smart routing
# import json

# def route_query_with_gemini(db_schema, user_question, db_documents):
#     gemini_prompt = f"""
# You are a MongoDB assistant. Use the schema:\n{db_schema}\n
# The user asked: {user_question}
# Relevant documents: {json.dumps(db_documents)}
# Now answer the question in simple terms.
# Return ONLY a JSON like:
# {{
#   "answer": "..."
# }}
# """

#     gemini_response = call_gemini_model(gemini_prompt)

#     try:
#         parsed = json.loads(gemini_response)
#         return parsed['answer']
#     except Exception as e:
#         print("[Fallback] Failed to parse Gemini response.")
#         print("Gemini raw response:", gemini_response)
#         return "[Fallback] Failed to understand the AI response. Please refine your question or check backend."


import google.generativeai as genai
import os

genai.configure(api_key=os.getenv("GEMINI_API_KEY"))

def gemini_call(system_prompt, user_prompt):
    """Send a system and user prompt to Gemini and return its reply."""
    model = genai.GenerativeModel("gemini-2.0-flash")
    response = model.generate_content([system_prompt, user_prompt])
    return response.text.strip()
