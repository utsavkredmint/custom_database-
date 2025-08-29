# from genai_wrapper import call_gemini  # Your Gemini API wrapper

# def gemini_output(db_metadata, user_question):
#     prompt = f"""
# You are a database assistant. Based on the following database schema and question, determine:
# 1. Which database and collection to use
# 2. What MongoDB query filter to apply
# 3. What fields to return

# Schema:
# {db_metadata}

# Question:
# {user_question}

# Respond in JSON like:
# {{
#   "database": "...",
#   "collection": "...",
#   "filter": {{...}},
#   "fields_to_return": [...]
# }}
# """
#     response = call_gemini(prompt)
#     return response
