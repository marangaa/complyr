"""Seed Docker MongoDB with LLM-generated test data via Vertex AI."""

import os
import sys

from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv()

DOMAIN = "healthcare"
NUM_DOCS = 30
DB_NAME = "complyr_test"
MONGO_URI = os.environ.get("MONGODB_URI", "mongodb://localhost:27017")


def main():
    from complyr.data.generator import generate_dataset

    print(f"Connecting to MongoDB at {MONGO_URI}")
    client = MongoClient(MONGO_URI)
    client.admin.command("ping")
    print("  Connection OK")

    print(f"Dropping existing '{DB_NAME}' database...")
    client.drop_database(DB_NAME)

    print(f"Generating {DOMAIN} dataset ({NUM_DOCS} docs per collection) via Gemini...")
    result = generate_dataset(domain=DOMAIN, num_docs=NUM_DOCS, output_dir=None)

    db = client[DB_NAME]
    for coll_name, docs in result.items():
        if docs:
            db[coll_name].insert_many(docs)
            print(f"  Inserted {len(docs)} docs into '{coll_name}'")

    collections = db.list_collection_names()
    print(f"\nDatabase '{DB_NAME}' seeded with collections: {collections}")
    for coll in collections:
        print(f"  {coll}: {db[coll].count_documents({})} documents")

    client.close()
    print("\nDone.")


if __name__ == "__main__":
    main()
