pip install flask flask-cors python-dotenv pymongo sentence-transformers faiss-cpu langchain langchain-google-genai numpy tqdm

MONGODB_URI=your_mongo_uri
MONGO_DB_NAME=mydb
MONGO_COLLECTION_NAME=docs
GOOGLE_API_KEY=your_google_api_key
# optional tuning:
EMBED_MODEL_NAME=all-MiniLM-L6-v2
FAISS_INDEX_PATH=./faiss_index.faiss
CHUNKS_PATH=./chunks.pkl
FIELDS=title,body          # or leave empty for full doc
CHUNK_SIZE=1000
CHUNK_OVERLAP=120
BATCH_SIZE=64
GEMINI_MODEL=gemini-1.5-pro
HOST=0.0.0.0
PORT=5000


 brew tap mongodb/brew
 brew install mongodb-community@7.0
 brew services start mongodb-community@7.0
ps aux | grep -v grep | grep mongod
