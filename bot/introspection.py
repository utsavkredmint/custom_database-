from pymongo import MongoClient

def introspect_schema(mongo_uri):
    client = MongoClient(mongo_uri)
    schema = {}

    # Skip internal/system databases
    skip_dbs = {"admin", "local", "config"}

    for db_name in client.list_database_names():
        if db_name in skip_dbs:
            continue

        db = client[db_name]
        collections_info = {}

        for collection_name in db.list_collection_names():
            try:
                sample_doc = db[collection_name].find_one()
                if sample_doc:
                    collections_info[collection_name] = list(sample_doc.keys())
            except Exception as e:
                print(f"[SKIP] {db_name}.{collection_name} - Error: {e}")
                continue

        if collections_info:
            schema[db_name] = collections_info

    return schema
