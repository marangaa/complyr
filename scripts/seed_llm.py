"""Seed MongoDB with LLM-generated test data for demo companies.

Usage:
    python scripts/seed_llm.py --company healthfirst --patients 10
    python scripts/seed_llm.py --company paystream --customers 10
    python scripts/seed_llm.py --company all --patients 10
"""

import argparse
import os

from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv()

MONGO_URI = os.environ.get("MONGODB_URI", "mongodb://localhost:27017")


def main():
    parser = argparse.ArgumentParser(description="Seed MongoDB with demo company data")
    parser.add_argument("--company", default="healthfirst",
                        choices=["healthfirst", "paystream", "all"],
                        help="Company to seed (default: healthfirst)")
    parser.add_argument("--patients", type=int, default=None,
                        help="Target patient count for healthfirst (default: 200)")
    parser.add_argument("--customers", type=int, default=None,
                        help="Target customer count for paystream (default: 200)")
    args = parser.parse_args()

    from complyr.data.generator import generate_dataset

    print(f"Connecting to MongoDB at {MONGO_URI}")
    c = MongoClient(MONGO_URI)
    c.admin.command("ping")
    print("  Connection OK")
    c.close()

    companies = ["healthfirst", "paystream"] if args.company == "all" else [args.company]

    for company in companies:
        db_name = f"complyr_{company}"
        num_root = args.patients if company == "healthfirst" else args.customers

        print(f"\n{'='*50}")
        print(f"Seeding: {company} -> {db_name}")
        print(f"{'='*50}")

        c = MongoClient(MONGO_URI)
        c.drop_database(db_name)
        c.close()

        generate_dataset(
            company=company,
            num_root=num_root,
            mongo_uri=MONGO_URI,
            db_name=db_name,
            drop_existing=False,
        )

    print(f"\nDone. Databases seeded:")
    c = MongoClient(MONGO_URI)
    for db_name in sorted(c.list_database_names()):
        if db_name.startswith("complyr_"):
            db = c[db_name]
            colls = db.list_collection_names()
            total = sum(db[coll].count_documents({}) for coll in colls)
            print(f"  {db_name}: {len(colls)} collections, {total} docs")
    c.close()


if __name__ == "__main__":
    main()
