"""Seed Complyr test database with realistic healthcare data."""

import os
import random
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv
from faker import Faker
from pymongo import MongoClient

load_dotenv()

fake = Faker()
random.seed(42)
fake.seed_instance(42)

NUM_PATIENTS = 200
NUM_ENCOUNTERS = 500
NUM_INSURANCE = 200

DIAGNOSES = [
    ("E11.9", "Type 2 diabetes without complications"),
    ("I10", "Essential hypertension"),
    ("J45.0", "Predominantly allergic asthma"),
    ("F32.1", "Major depressive disorder, moderate"),
    ("M17.9", "Osteoarthritis of knee, unspecified"),
    ("N18.3", "Chronic kidney disease, stage 3"),
    ("I25.10", "Atherosclerotic heart disease"),
    ("J44.9", "Chronic obstructive pulmonary disease"),
    ("E78.5", "Hyperlipidemia"),
    ("M54.5", "Low back pain"),
    ("K21.9", "GERD without esophagitis"),
    ("E03.9", "Hypothyroidism"),
    ("G47.33", "Obstructive sleep apnea"),
    ("F41.1", "Generalized anxiety disorder"),
    ("N40.0", "Benign prostatic hyperplasia"),
]

MEDICATIONS = [
    "Metformin 500mg", "Lisinopril 10mg",
    "Albuterol 90mcg", "Sertraline 50mg",
    "Atorvastatin 20mg", "Omeprazole 20mg",
    "Levothyroxine 75mcg", "Amlodipine 5mg",
    "Losartan 25mg", "Hydrochlorothiazide 12.5mg",
]

PROCEDURES = [
    "99213 - Office visit, established patient, low complexity",
    "99214 - Office visit, established patient, moderate complexity",
    "93000 - ECG with interpretation",
    "80048 - Basic metabolic panel",
    "85025 - Complete blood count",
    "81001 - Urinalysis with microscopy",
    "71045 - Chest X-ray, 1 view",
    "20610 - Joint aspiration/injection",
]

PROVIDERS = [
    "Dr. Sarah Chen", "Dr. Michael Okafor",
    "Dr. James Rodriguez", "Dr. Priya Patel",
    "Dr. William Taylor",
]

INSURANCE_PLANS = [
    "Blue Cross PPO", "Aetna HMO",
    "Cigna EPO", "United Healthcare POS",
    "Medicare Part B", "Medicaid",
]


def seed():
    uri = os.environ["MONGODB_URI"]
    client = MongoClient(uri)
    db = client["complyr_test"]

    print("Dropping existing complyr_test database...")
    client.drop_database("complyr_test")

    print(f"Generating {NUM_PATIENTS} patients...")
    patients = []
    for _ in range(NUM_PATIENTS):
        dob = fake.date_of_birth(minimum_age=18, maximum_age=90)
        patients.append({
            "mrn": f"MRN-{fake.unique.random_number(digits=7)}",
            "first_name": fake.first_name(),
            "last_name": fake.last_name(),
            "dob": dob.isoformat(),
            "gender": random.choice(["M", "F", "Other"]),
            "ssn": fake.ssn(),
            "phone": fake.phone_number(),
            "email": fake.email(),
            "address": {
                "street": fake.street_address(),
                "city": fake.city(),
                "state": fake.state_abbr(),
                "zip": fake.zipcode(),
            },
            "emergency_contact": {
                "name": fake.name(),
                "relationship": random.choice(["spouse", "parent", "sibling", "friend"]),
                "phone": fake.phone_number(),
            },
            "created_at": datetime.now(timezone.utc).isoformat(),
        })

    db.patients.insert_many(patients)
    print(f"  Inserted {NUM_PATIENTS} patients")

    print(f"Generating {NUM_ENCOUNTERS} encounters...")
    encounters = []
    for _ in range(NUM_ENCOUNTERS):
        patient = random.choice(patients)
        encounter_date = fake.date_between(start_date="-2y", end_date="today")
        diagnosis = random.choice(DIAGNOSES)
        encounters.append({
            "encounter_id": f"ENC-{fake.unique.random_number(digits=8)}",
            "mrn": patient["mrn"],
            "patient_name": f"{patient['first_name']} {patient['last_name']}",
            "date": encounter_date.isoformat(),
            "type": random.choice(["office_visit", "follow_up", "emergency", "telehealth"]),
            "provider": random.choice(PROVIDERS),
            "diagnosis_code": diagnosis[0],
            "diagnosis_description": diagnosis[1],
            "medications": random.sample(MEDICATIONS, k=random.randint(1, 4)),
            "procedures": random.sample(PROCEDURES, k=random.randint(1, 3)),
            "notes": fake.text(max_nb_chars=200),
            "billed_amount": round(random.uniform(50, 5000), 2),
        })

    db.encounters.insert_many(encounters)
    print(f"  Inserted {NUM_ENCOUNTERS} encounters")

    print(f"Generating {NUM_INSURANCE} insurance records...")
    insurance_records = []
    for patient in patients[:NUM_INSURANCE]:
        effective = fake.date_between(start_date="-3y", end_date="today")
        insurance_records.append({
            "policy_id": f"POL-{fake.unique.random_number(digits=9)}",
            "mrn": patient["mrn"],
            "member_name": f"{patient['first_name']} {patient['last_name']}",
            "member_dob": patient["dob"],
            "plan_name": random.choice(INSURANCE_PLANS),
            "group_number": fake.bothify(text="GRP-??-######"),
            "member_id": fake.bothify(text="MEM-#########"),
            "effective_date": effective.isoformat(),
            "termination_date": (
                effective + timedelta(days=365)
            ).isoformat() if random.random() < 0.1 else None,
            "copay": random.choice([10, 20, 30, 50]),
            "deductible": random.choice([500, 1000, 2000, 5000]),
            "out_of_pocket_max": random.choice([2000, 5000, 8000, 10000]),
        })

    db.insurance.insert_many(insurance_records)
    print(f"  Inserted {NUM_INSURANCE} insurance records")

    collections = db.list_collection_names()
    print(f"\nDatabase 'complyr_test' is ready with collections: {collections}")
    for coll in collections:
        print(f"  {coll}: {db[coll].count_documents({})} documents")

    client.close()


if __name__ == "__main__":
    seed()
