"""Synthetic test data generator for Complyr.

Calls Gemini with response_schema to generate realistic, domain-coherent
MongoDB schemas, then fills values with faker. Requires GEMINI_API_KEY.

The LLM path produces authentic field names because Gemini draws on
real-world knowledge of healthcare, fintech, e-commerce, and HR data
models — giving us field names like `attending_npi`, `merchant_category_code`,
`abandoned_cart_at`, and `benefit_elections` that a hand-written list
would miss.
"""

import json
import os
import random
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from faker import Faker

from complyr.data.models import DomainSchemas, CollectionSchema, SchemaField

fake = Faker()
_seed = 42
fake.seed_instance(_seed)
random.seed(_seed)


# ── LLM prompt builder ──────────────────────────────────────────────────────

DOMAIN_DESCRIPTIONS = {
    "healthcare": (
        "A hospital/healthcare system with patient records, clinical data, diagnoses, "
        "medications, insurance information, and provider details. HIPAA-regulated. "
        "Follows FHIR and openEHR data modeling conventions."
    ),
    "fintech": (
        "A financial services platform with bank accounts, credit cards, transactions, "
        "loans, and customer profiles. PCI-DSS-regulated. Includes payment processing, "
        "ACH transfers, and card management data."
    ),
    "ecommerce": (
        "An e-commerce platform with customer accounts, product catalogs, orders, "
        "shopping carts, payments, and shipping information. GDPR/CCPA-regulated. "
        "Includes browsing history and recommendations data."
    ),
    "hr": (
        "An HR/payroll system with employee records, compensation, benefits, "
        "performance reviews, time tracking, and onboarding documents. "
        "GDPR-regulated. Includes banking details for direct deposit."
    ),
    "education": (
        "An educational institution system with student records, enrollments, "
        "grades, transcripts, faculty information, and financial aid data. "
        "FERPA-regulated in the US, GDPR in Europe."
    ),
    "government": (
        "A government services system with citizen records, tax filings, benefits, "
        "licenses, permits, and case management data. Various regulations apply "
        "depending on jurisdiction."
    ),
}


def _build_llm_prompt(domain: str) -> str:
    """Build the prompt for Gemini to generate a realistic schema."""
    desc = DOMAIN_DESCRIPTIONS.get(domain, f"A {domain} database.")
    return f"""Generate a realistic MongoDB schema for this domain:

Domain: {domain}
Description: {desc}

Requirements:
- Use realistic field names that would appear in a production MongoDB database
- Follow MongoDB conventions: snake_case, plural collection names, embedded objects for related data
- Include 15-25 fields per collection with accurate BSON types
- Mark PII fields with the correct pii_type, severity, and regulation
- Include nested/embedded objects where realistic (e.g. address as sub-object, payment_method as sub-object)
- Some fields should NOT be PII (e.g. internal IDs, timestamps, status flags)
- Include 2-4 collections per domain

Real-world examples of good field names for reference:
- Healthcare: mrn, diagnosis_codes (array), attending_npi, referring_provider, 
  insurance_id, policy_holder, claim_id, rendering_provider, icd_codes, 
  procedure_codes, pharmacy_claims, prior_authorizations
- Fintech: card_present (bool), avs_result, merchant_category_code, 
  settlement_date, ach_return_code, account_routing, plaid_access_token, 
  statement_balance, apr, credit_limit, payment_due_date
- E-commerce: abandoned_cart_at, wishlist_items, subscription_tier, 
  referral_source, marketing_opt_in, session_id, user_agent, 
  shipping_method, tracking_number, gift_card_code, loyalty_points
- HR: cost_center, pay_grade, hire_date, termination_date, 
  performance_rating, emergency_contacts (array), direct_deposit_info (object),
  tax_withholding, benefit_elections, accrual_balances"""


def _generate_schema_via_llm(domain: str) -> DomainSchemas:
    """Call Gemini with response_schema to generate a domain schema.

    Supports Vertex AI (preferred) or Gemini Developer API.
    Vertex AI is used when GOOGLE_GENAI_USE_VERTEXAI=true.
    Falls back to GEMINI_API_KEY if set.
    """
    from google import genai

    use_vertex = os.environ.get("GOOGLE_GENAI_USE_VERTEXAI", "").lower() == "true"
    api_key = os.environ.get("GEMINI_API_KEY")

    if use_vertex:
        project = os.environ.get("GOOGLE_CLOUD_PROJECT")
        location = os.environ.get("GOOGLE_CLOUD_LOCATION", "global")
        if not project:
            raise RuntimeError(
                "GOOGLE_CLOUD_PROJECT not set. Required when using Vertex AI. "
                "Set it in your .env or environment."
            )
        client = genai.Client(vertexai=True, project=project, location=location)
    elif api_key:
        client = genai.Client(api_key=api_key)
    else:
        raise RuntimeError(
            "No authentication method available. Set GOOGLE_GENAI_USE_VERTEXAI=true "
            "with GOOGLE_CLOUD_PROJECT, or set GEMINI_API_KEY."
        )

    prompt = _build_llm_prompt(domain)
    response = client.models.generate_content(
        model="gemini-3.1-pro-preview",
        contents=prompt,
        config={
            "response_mime_type": "application/json",
            "response_schema": DomainSchemas,
            "temperature": 0.3,
        },
    )
    result = response.parsed
    if not result:
        raise RuntimeError(f"Gemini returned empty schema for domain '{domain}'")
    return result


# ── Value generation ────────────────────────────────────────────────────────

def _gen_value(field: SchemaField) -> Any:
    """Generate a realistic value for a given SchemaField."""
    bson_type = field.type.lower()

    if bson_type == "string":
        return _gen_string(field)
    elif bson_type == "int" or bson_type == "integer":
        return fake.random_int(min=0, max=100000)
    elif bson_type == "float" or bson_type == "double":
        return round(random.uniform(0, 10000), 2)
    elif bson_type == "bool" or bson_type == "boolean":
        return fake.boolean()
    elif bson_type == "date":
        return str(fake.date_between(start_date="-10y", end_date="today"))
    elif bson_type == "array":
        return _gen_array(field)
    elif bson_type == "object" or bson_type == "mixed":
        return _gen_object(field)
    return fake.word()


def _gen_string(field: SchemaField) -> str:
    """Generate a string value based on field context."""
    pii = field.pii_type or ""
    name = field.name.lower()

    if "email" in name or "email" in pii.lower():
        return fake.email()
    if "phone" in name or "phone" in pii.lower():
        return fake.phone_number()
    if "ssn" in name or "social" in name or "social security" in pii.lower():
        return fake.ssn()
    if "credit" in name or "card" in name or "credit card" in pii.lower():
        if "cvv" in name or "cvc" in name or "security" in name:
            return "***"
        if "expir" in name:
            return fake.credit_card_expire()
        return fake.credit_card_number()
    if "passport" in name:
        return fake.passport_number()
    if "license" in name and "driver" in name:
        return fake.license_plate()
    if "bank" in name or "account" in name or "routing" in name:
        return "****" + str(fake.random_number(digits=4))
    if "tax" in name or "ein" in name:
        return fake.ssn()
    if "ip" in name or "ip_address" in name:
        return fake.ipv4()
    if "address" in name or "street" in name:
        return fake.address().replace("\n", ", ")
    if "city" in name:
        return fake.city()
    if "state" in name:
        return fake.state()
    if "zip" in name or "postal" in name:
        return fake.zipcode()
    if "first" in name or "first_name" in name:
        return fake.first_name()
    if "last" in name or "last_name" in name:
        return fake.last_name()
    if "name" in name:
        return fake.name()
    if "url" in name or "website" in name:
        return fake.url()
    if "uuid" in name or "_id" in name:
        return fake.uuid4()
    if "password" in name or "secret" in name or "token" in name:
        return fake.password(length=24)
    if "api" in name and "key" in name:
        return fake.sha256(raw_output=False)[:32]
    if "company" in name or "employer" in name:
        return fake.company()
    if "job" in name or "title" in name:
        return fake.job()
    if "diagnosis" in name or "condition" in name:
        return random.choice([
            "Type 2 Diabetes", "Hypertension", "Asthma",
            "Major depressive disorder", "Osteoarthritis",
        ])
    if "medication" in name or "drug" in name:
        return random.choice(["Metformin 500mg", "Lisinopril 10mg", "Albuterol 90mcg"])
    if "provider" in name or "doctor" in name:
        return "Dr. " + fake.name()

    return field.example_value if field.example_value else fake.word()


def _gen_array(field: SchemaField) -> list[Any]:
    """Generate an array of values."""
    length = random.randint(1, 5)
    elements = []
    for _ in range(length):
        # Generate string items using context
        name = field.name.lower()
        if "diagnosis" in name or "icd" in name:
            elements.append(random.choice(["E11.9", "I10", "J45.0", "F32.1", "M17.9"]))
        elif "medication" in name or "drug" in name:
            elements.append(random.choice(["Metformin 500mg", "Lisinopril 10mg", "Albuterol 90mcg"]))
        elif "allerg" in name:
            elements.append(random.choice(["Penicillin", "Sulfa", "Peanuts", "Latex"]))
        elif "code" in name:
            elements.append(fake.bothify(text="??-####"))
        else:
            elements.append(fake.word())
    return elements


def _gen_object(field: SchemaField) -> dict[str, Any]:
    """Generate a simple sub-document."""
    name = field.name.lower()
    if "address" in name:
        return {
            "street": fake.street_address(),
            "city": fake.city(),
            "state": fake.state_abbr(),
            "zip": fake.zipcode(),
        }
    if "payment" in name or "card" in name:
        return {
            "type": random.choice(["visa", "mastercard", "amex"]),
            "last_four": str(fake.random_number(digits=4)),
            "expiry": fake.credit_card_expire(),
        }
    if "contact" in name or "emergency" in name:
        return {
            "name": fake.name(),
            "relationship": random.choice(["spouse", "parent", "sibling", "friend"]),
            "phone": fake.phone_number(),
        }
    return {"key": fake.word(), "value": fake.word()}


# ── Public API ──────────────────────────────────────────────────────────────

def generate_dataset(
    domain: str = "healthcare",
    num_docs: int = 50,
    output_dir: str | Path | None = None,
) -> dict[str, list[dict]]:
    """Generate a synthetic dataset for a given compliance domain.

    Calls Gemini with response_schema to generate realistic schemas,
    then fills values with faker. Uses Vertex AI (preferred) or
    Gemini Developer API key for auth.

    Args:
        domain: Domain name (healthcare, fintech, ecommerce, hr, education, government).
        num_docs: Number of documents per collection.
        output_dir: If set, write JSON files to this directory.

    Returns:
        Dict mapping collection name to list of documents.
    """
    schemas: DomainSchemas = _generate_schema_via_llm(domain)
    collections = {c.collection_name: c.fields for c in schemas.collections}

    result = {}
    for coll_name, fields in collections.items():
        docs = []
        for _ in range(num_docs):
            doc = {}
            for field in fields:
                doc[field.name] = _gen_value(field)
            docs.append(doc)
        result[coll_name] = docs

    if output_dir:
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        for coll_name, docs in result.items():
            path = out / f"{coll_name}.json"
            path.write_text(json.dumps(docs, indent=2, default=str))
        meta = {
            "domain": domain,
            "description": schemas.description,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "num_docs_per_collection": num_docs,
            "source": "llm",
            "collections": {},
        }
        for coll_name, fields in collections.items():
            meta["collections"][coll_name] = [
                f.model_dump(exclude={"example_value"}) for f in fields
            ]
        meta_path = out / "_metadata.json"
        meta_path.write_text(json.dumps(meta, indent=2))

    return result


def get_expected_pii(domain: str) -> dict[str, list[dict]]:
    """Get the expected PII findings for a domain's dataset.

    Calls Gemini to generate schema, then extracts PII field metadata.
    Useful for assertions in tests.
    """
    schemas = _generate_schema_via_llm(domain)
    result = {}
    for coll in schemas.collections:
        pii_fields = [
            f.model_dump(exclude={"example_value"})
            for f in coll.fields
            if f.pii_type is not None
        ]
        if pii_fields:
            result[coll.collection_name] = pii_fields
    return result


def list_domains() -> list[str]:
    """List all domains supported by the LLM generator."""
    return list(DOMAIN_DESCRIPTIONS.keys())
