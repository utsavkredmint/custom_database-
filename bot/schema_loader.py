from introspection import introspect_schema
import os

mongo_uri = os.getenv("MONGO_URI", "mongodb://kredmintsuper:super%40%23%241234kredmint@10.160.0.6:27017/user?authSource=admin")
full_database_schema = introspect_schema(mongo_uri)
