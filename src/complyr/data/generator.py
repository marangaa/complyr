"""Synthetic test data generator for Complyr.

Generates realistic documents across multiple company domains using Gemini
with response_schema=list[ModelCls] for structured output. Collections are
generated in dependency order to maintain valid cross-references.

Companies:
  healthfirst — Healthcare (HIPAA): 10 collections
  paystream   — Fintech (PCI-DSS, GDPR): 4 collections
"""

import json
import os
import random
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from google import genai

from complyr.data.models import (
    AccountDoc,
    AllergyDoc,
    ClaimDoc,
    ConditionDoc,
    CustomerDoc,
    EncounterDoc,
    ImagingDoc,
    ImmunizationDoc,
    MedicationDoc,
    ObservationDoc,
    PatientDoc,
    PaymentMethodDoc,
    ProviderDoc,
    TransactionDoc,
)

MODEL = "gemini-3.1-pro-preview"
BATCH_SIZE = 20

# ── Company configs ───────────────────────────────────────────────────────────

COMPANIES = {
    "healthfirst": {
        "domain": "healthcare",
        "description": "HealthFirst Medical — a multi-specialty healthcare provider",
        "collections": [
            ("patients",        PatientDoc,        200,  []),
            ("providers",       ProviderDoc,        30,  []),
            ("encounters",      EncounterDoc,      500,  ["patients", "providers"]),
            ("conditions",      ConditionDoc,      400,  ["patients", "encounters"]),
            ("medications",     MedicationDoc,     300,  ["patients", "encounters", "providers"]),
            ("observations",    ObservationDoc,    500,  ["patients", "encounters"]),
            ("immunizations",   ImmunizationDoc,   100,  ["patients", "encounters", "providers"]),
            ("allergies",       AllergyDoc,         50,  ["patients", "encounters"]),
            ("imaging_studies",  ImagingDoc,         50,  ["patients", "encounters", "providers"]),
            ("claims",          ClaimDoc,          200,  ["patients", "encounters", "providers"]),
        ],
    },
    "paystream": {
        "domain": "fintech",
        "description": "PayStream — a payment processing platform serving 50K+ merchants",
        "collections": [
            ("customers",        CustomerDoc,       200,  []),
            ("accounts",         AccountDoc,        300,  ["customers"]),
            ("transactions",     TransactionDoc,    500,  ["customers", "accounts"]),
            ("payment_methods",  PaymentMethodDoc,  200,  ["customers"]),
        ],
    },
}

# ── Cross-reference helpers ───────────────────────────────────────────────────

CROSS_REF_FIELDS: dict[str, list[str]] = {
    "patients":       ["patient_id"],
    "providers":      ["provider_id", "prescribed_by", "administered_by", "ordered_by", "performed_by"],
    "encounters":     ["encounter_id"],
    "customers":      ["customer_id"],
    "accounts":       ["account_id"],
}

ID_FIELD: dict[str, str] = {
    "patients":         "patient_id",
    "providers":        "provider_id",
    "encounters":       "encounter_id",
    "conditions":       "condition_id",
    "medications":      "medication_id",
    "observations":     "observation_id",
    "immunizations":    "immunization_id",
    "allergies":        "allergy_id",
    "imaging_studies":  "imaging_id",
    "claims":           "claim_id",
    "customers":        "customer_id",
    "accounts":         "account_id",
    "transactions":     "transaction_id",
    "payment_methods":  "payment_method_id",
}

# ── Generation instructions ───────────────────────────────────────────────────

_INSTRUCTIONS: dict[str, str] = {
    # ── HealthFirst Medical: regional healthcare system serving 200K+ patients ──
    "patients": (
        "HealthFirst Medical is a regional healthcare network based in Columbus, Ohio, "
        "serving ~200,000 patients annually across 3 hospitals and 12 clinics. "
        "Patient demographics: 60% Ohio residents, 25% from neighboring states, "
        "15% snowbird/virtual care. Mix of urban (Columbus, Cleveland), suburban "
        "(Dublin, Westerville), and rural (Zanesville, Mansfield) addresses. "
        "patient_id format: PAT-0001. mrn format: MRN- followed by 5 digits. "
        "ssn format: XXX-XX-XXXX (fictional). Use realistic Ohio-area demographics. "
        "email: firstname.lastname@example.com. phone: (614) or (740) area codes. "
        "Include 1-2 insurance plans (UnitedHealth, Aetna, BCBS, Cigna, Humana, Medicare). "
        "Ages: mostly 25-85, with some pediatric. Include 0-3 known allergies."
    ),
    "providers": (
        "HealthFirst employs 450+ providers across specialties. provider_id: PROV-0001. "
        "npi: 10-digit NPI (fictional, Ohio-registered). "
        "Cover key departments: Cardiology (Dr. Patel, Dr. Chen), Family Medicine "
        "(Dr. Williams, Dr. Garcia), Pediatrics (Dr. Kim), Orthopedics (Dr. Thompson), "
        "Neurology (Dr. Rivera), OB/GYN (Dr. Anderson), Emergency Medicine, Psychiatry, "
        "Dermatology, Oncology. Mix of MDs, DOs, NPs, and PAs."
    ),
    "encounters": (
        "Generate patient visits to HealthFirst facilities. encounter_id: ENC-0001. "
        "Facilities: HealthFirst Mercy General Hospital (Columbus), HealthFirst River Valley "
        "Clinic (Dublin), HealthFirst Urgent Care (Westerville), HealthFirst North "
        "Campus (Mansfield). Encounter types: outpatient (55%), inpatient (15%), "
        "emergency (15%), telehealth (15%). Include 1-3 ICD-10 diagnoses. "
        "Record realistic vital signs for each visit (some abnormal)."
    ),
    "conditions": (
        "Generate diagnosed conditions for HealthFirst patients. condition_id: COND-0001. "
        "Use realistic ICD-10-CM codes reflecting Ohio/Midwest health patterns: "
        "I10 (hypertension), E11.9 (type 2 diabetes), J44.9 (COPD), E78.5 (hyperlipidemia), "
        "M81.0 (osteoporosis), F32.9 (depression), I25.10 (CAD), E66.9 (obesity), "
        "J45.909 (asthma), N18.3 (CKD stage 3). Status: active, chronic, resolved, remission."
    ),
    "medications": (
        "Prescriptions issued by HealthFirst providers. medication_id: MED-0001. "
        "Common medications reflecting the patient population: Metformin 500mg/1000mg, "
        "Lisinopril 10mg/20mg, Atorvastatin 20mg/40mg, Albuterol 90mcg inhaler, "
        "Omeprazole 20mg, Levothyroxine 75mcg/100mcg, Amlodipine 5mg, Sertraline 50mg, "
        "Metoprolol 25mg, Gabapentin 300mg. Use RxNorm codes. "
        "Include dosage, frequency (daily, BID, PRN), route (oral, inhaler, topical)."
    ),
    "observations": (
        "Lab results and vital signs recorded at HealthFirst facilities. observation_id: OBS-0001. "
        "Common LOINC-coded observations: 8867-4 (Heart rate), 8480-6 (Systolic BP), "
        "8462-4 (Diastolic BP), 8310-5 (Temperature), 2339-0 (Glucose), "
        "4544-3 (Hematocrit), 2093-3 (Total Cholesterol), 2085-9 (HDL), "
        "2089-1 (LDL), 2951-2 (Sodium), 2823-3 (Potassium), 2160-0 (Creatinine). "
        "Mix normal, borderline, and abnormal results with proper reference ranges."
    ),
    "immunizations": (
        "Vaccination records for HealthFirst patients. immunization_id: IMM-0001. "
        "CVX-coded vaccines: CVX 140/141/150 (Influenza - various seasons), "
        "CVX 207/208/212 (COVID-19 - Pfizer/Moderna), CVX 115 (TDAP booster), "
        "CVX 03 (MMR), CVX 08 (Hepatitis B), CVX 62/118 (HPV), "
        "CVX 33/152 (Pneumococcal - Prevnar 13/Pneumovax 23), CVX 139 (Shingles). "
        "Manufacturers: Pfizer, Moderna, Merck, GSK, Sanofi. "
        "Route: IM, Subcutaneous. Administered by HealthFirst providers."
    ),
    "allergies": (
        "Documented allergies for HealthFirst patients. allergy_id: ALG-0001. "
        "Categories: medication (Penicillin, Sulfa antibiotics, Codeine, NSAIDs, "
        "ACE inhibitors), food (Peanuts, Tree nuts, Shellfish, Eggs, Milk), "
        "environmental (Latex, Pollen, Dust mites, Bee stings), biologic (Contrast dye). "
        "Severity: mild (rash), moderate (hives, swelling), severe (anaphylaxis). "
        "Most patients have 0-2 allergies. Include onset date and reaction details."
    ),
    "imaging_studies": (
        "Radiology studies ordered at HealthFirst. imaging_id: IMG-0001. "
        "Modalities: XR (chest, extremities, spine - most common), CT (head, abdomen, "
        "chest - with/without contrast), MR (brain, lumbar spine, knee, shoulder), "
        "US (abdomen, pelvic, thyroid, vascular), NM (bone scan, cardiac stress), "
        "PET (oncology follow-up). Each study has an ordering provider and "
        "performing radiologist (both HealthFirst providers). "
        "Status: scheduled, completed, cancelled. Include clinical findings."
    ),
    "claims": (
        "Insurance claims submitted by HealthFirst to payers. claim_id: CLM-0001. "
        "Claim types: professional (physician services - 50%), institutional "
        "(hospital stays - 30%), pharmacy (15%), other (5%). "
        "Payers: UnitedHealthcare, Aetna, BCBS of Ohio, Cigna, Humana, "
        "Medicare Part B, Ohio Medicaid. Include 1-3 CPT-coded line items. "
        "Status: submitted (40%), paid (45%), denied (10%), appealed (5%). "
        "Denied claims should reference specific denial reasons. "
        "Reasonable amounts: office visit $100-300, ER visit $500-2500, "
        "surgery $2000-15000, imaging $200-3000."
    ),
    # ── PayStream: payment processor serving 15K+ small businesses ──
    "customers": (
        "PayStream is a payment processing platform based in Austin, TX, serving "
        "~15,000 small and mid-size businesses across the US. Customers are mostly "
        "business owners, independent contractors, and freelancers (ages 22-65). "
        "customer_id: CUST-0001. ssn_tin: fictional SSN (XXX-XX-XXXX) or EIN (XX-XXXXXXX). "
        "Emails use real-sounding domains (gmail, yahoo, outlook, or business domains like "
        "@rivercityplumbing.com). Phone: varied US area codes, not just 555. "
        "Addresses: mostly Austin/Dallas/Houston/San Antonio for Texas customers, "
        "plus Chicago, Denver, Portland, Atlanta, Nashville for distributed ones. "
        "created_at spans 2020-2025. About 10% inactive accounts (churned, suspended)."
    ),
    "accounts": (
        "Financial accounts linked to PayStream customers. Each customer has 1-3 accounts. "
        "account_id: ACCT-0001. account_number: masked showing last 4 digits. "
        "routing_number: real US ABA routing numbers (Wells Fargo: 121000248, "
        "Chase: 021000021, BofA: 026009593, US Bank: 123103729, regional banks). "
        "Types: checking (50%), savings (25%), credit_card (15%), money_market (10%). "
        "Balances: checking $500-25,000, savings $100-50,000, credit_card $-500 to $-15,000. "
        "Status: active (85%), frozen (5% - fraud holds, disputes), closed (10%)."
    ),
    "transactions": (
        "Payment transactions processed through PayStream. transaction_id: TXN-0001. "
        "Types: purchase (60%), transfer (15%), refund (10%), deposit (10%), fee (5%). "
        "Merchants should reflect PayStream's small business customer base: "
        "retail (Corner Market, Oak & Pine Goods, The Book Nook), food service "
        "(Blue Door Cafe, El Sol Taqueria, Golden Wok, River City Coffee), services "
        "(Metro Dental, Green Leaf Landscaping, Speedy Lube, City Tailor), "
        "professional (SoundWave Studio, CloudNine Web Design, Precision Accounting), "
        "subscriptions (FitLife Gym, Daily News Digital, CloudSync Storage). "
        "Mix big merchants too: Target, Home Depot, Shell, Walgreens, Delta Airlines. "
        "Amounts: $3.50 (coffee) to $8,500 (equipment purchase). "
        "Status: completed (85%), pending (8%), failed (5%), reversed (2%)."
    ),
    "payment_methods": (
        "Stored payment methods for PayStream customers. payment_method_id: PMT-0001. "
        "method_type: credit_card (60%), debit_card (25%), bank_account (15%). "
        "card_number: last 4 digits visible, rest masked (****-****-****-XXXX). "
        "card_brand: Visa (50%), Mastercard (30%), Amex (15%), Discover (5%). "
        "cardholder names should match customer names. Expiration: 2026-2029. "
        "Billing addresses should match customer addresses. 1-2 methods per customer. "
        "is_default: one per customer marked as default."
    ),
}


# ── Client ────────────────────────────────────────────────────────────────────

def _create_client() -> genai.Client:
    use_vertex = os.environ.get("GOOGLE_GENAI_USE_VERTEXAI", "").lower() == "true"
    api_key = os.environ.get("GEMINI_API_KEY")
    if use_vertex:
        project = os.environ.get("GOOGLE_CLOUD_PROJECT")
        location = os.environ.get("GOOGLE_CLOUD_LOCATION", "global")
        if not project:
            raise RuntimeError("GOOGLE_CLOUD_PROJECT not set.")
        return genai.Client(vertexai=True, project=project, location=location)
    elif api_key:
        return genai.Client(api_key=api_key)
    raise RuntimeError("No auth. Set GOOGLE_GENAI_USE_VERTEXAI=true + GOOGLE_CLOUD_PROJECT, or GEMINI_API_KEY.")


# ── Prompt builder ────────────────────────────────────────────────────────────

def _build_prompt(company_name: str, collection_name: str, batch_size: int, dep_ids: dict[str, set[str]]) -> str:
    company = COMPANIES[company_name]
    instruction = _INSTRUCTIONS[collection_name]
    parts = [
        f"You are generating realistic synthetic data for {company['domain']} compliance auditing.",
        f"Company: {company['description']}.",
        "",
        f"Generate EXACTLY {batch_size} documents for '{collection_name}'.",
        "Return ONLY a JSON array matching the required schema.",
        "",
        "REQUIREMENTS:",
        "- Realistic values appropriate for the domain",
        "- Consistent ID formats as specified",
        "- Proper industry terminology and codes",
    ]
    for dep_name, ids in dep_ids.items():
        if ids:
            sorted_ids = sorted(ids)
            id_list = ", ".join(sorted_ids[:12])
            parts.append(f"- Reference EXISTING '{dep_name}' IDs: {id_list}")
            if len(ids) > 12:
                parts.append(f"  (range: {sorted_ids[0]} to {sorted_ids[-1]}, {len(ids)} total)")
        else:
            parts.append(f"- First batch for '{dep_name}'")
    parts.append("")
    parts.append(f"PRIMARY INSTRUCTION: {instruction}")
    parts.append("")
    parts.append("Each document MUST include ALL required fields.")
    return "\n".join(parts)


# ── Cross-reference fixing ────────────────────────────────────────────────────

def _fix_cross_references(docs: list[dict], dep_ids: dict[str, set[str]]) -> list[dict]:
    for doc in docs:
        for dep_name, valid_ids in dep_ids.items():
            if not valid_ids:
                continue
            valid_list = list(valid_ids)
            for field in CROSS_REF_FIELDS.get(dep_name, []):
                if field in doc:
                    val = doc[field]
                    if isinstance(val, list):
                        doc[field] = [v if v in valid_ids else random.choice(valid_list) for v in val]
                    elif isinstance(val, str) and val not in valid_ids:
                        doc[field] = random.choice(valid_list)
    return docs


# ── Batch generation ──────────────────────────────────────────────────────────

def _generate_batch(client: genai.Client, model_cls: type, prompt: str) -> list[dict]:
    response = client.models.generate_content(
        model=MODEL,
        contents=prompt,
        config={
            "response_mime_type": "application/json",
            "response_schema": list[model_cls],
            "temperature": 0.7,
            "top_p": 0.95,
        },
    )
    parsed = response.parsed
    if parsed is None:
        raise RuntimeError("Gemini returned empty parsed response")
    return [doc.model_dump() for doc in parsed]


# ── Public API ────────────────────────────────────────────────────────────────

def generate_dataset(
    company: str = "healthfirst",
    num_root: int | None = None,
    output_dir: str | Path | None = None,
    mongo_uri: str | None = None,
    db_name: str = "complyr_healthfirst",
    drop_existing: bool = True,
) -> dict[str, list[dict]]:
    """Generate a complete dataset for a company.

    Args:
        company: Company key ('healthfirst' or 'paystream').
        num_root: Target count for the root collection (patients/customers).
                  Default is the config default (200).
        output_dir: Write JSON files here if set.
        mongo_uri: Insert into MongoDB if set.
        db_name: MongoDB database name.
        drop_existing: Drop database before seeding.

    Returns:
        Dict mapping collection name -> list of documents.
    """
    if company not in COMPANIES:
        raise ValueError(f"Unknown company '{company}'. Options: {list(COMPANIES.keys())}")

    client = _create_client()
    cfg = COMPANIES[company]

    configs = list(cfg["collections"])
    if num_root is not None:
        root_name, root_cls, root_count, root_deps = configs[0]
        scale = num_root / root_count
        configs = [(name, cls, max(1, int(cnt * scale)), deps) for name, cls, cnt, deps in configs]

    dep_ids: dict[str, set[str]] = defaultdict(set)
    result: dict[str, list[dict]] = {}
    total = 0

    for name, model_cls, target, deps in configs:
        print(f"\nGenerating {target} docs for '{name}'...")
        batch_docs: list[dict] = []
        remaining = target
        batch_num = 0

        while remaining > 0:
            current = min(BATCH_SIZE, remaining)
            deps_context = {d: dep_ids[d] for d in deps}
            prompt = _build_prompt(company, name, current, deps_context)

            print(f"  Batch {batch_num + 1}: {current} docs...")
            try:
                docs = _generate_batch(client, model_cls, prompt)
            except Exception as e:
                print(f"  Error: {e}, retrying in 5s...")
                time.sleep(5)
                docs = _generate_batch(client, model_cls, prompt)

            docs = _fix_cross_references(docs, deps_context)
            batch_docs.extend(docs)

            id_field = ID_FIELD[name]
            for doc in docs:
                if id_field in doc:
                    dep_ids[name].add(doc[id_field])

            remaining -= current
            batch_num += 1
            if remaining > 0:
                time.sleep(0.5)
            if batch_num >= 100:
                print(f"  Stopped after 100 batches")
                break

        result[name] = batch_docs
        total += len(batch_docs)
        print(f"  -> {len(batch_docs)} docs for '{name}'")

    print(f"\nTotal: {total} documents across {len(result)} collections")

    if mongo_uri:
        from pymongo import MongoClient
        mc = MongoClient(mongo_uri)
        if drop_existing:
            mc.drop_database(db_name)
        db = mc[db_name]
        for coll_name, docs in result.items():
            if docs:
                db[coll_name].insert_many(docs)
                print(f"  Inserted {len(docs)} into '{coll_name}'")
        print(f"\nDatabase '{db_name}' seeded.")
        mc.close()

    if output_dir:
        out = Path(output_dir) / company
        out.mkdir(parents=True, exist_ok=True)
        for coll_name, docs in result.items():
            (out / f"{coll_name}.json").write_text(json.dumps(docs, indent=2, default=str))
        (out / "_metadata.json").write_text(json.dumps({
            "company": company,
            "domain": cfg["domain"],
            "description": cfg["description"],
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "num_collections": len(result),
            "num_documents": total,
        }, indent=2))

    return result
