"""Tests for the data generator module — Pydantic models and faker value generation.

The LLM-powered schema generation requires GEMINI_API_KEY and is tested
separately (integration test). Here we test:
- Pydantic model validation
- Faker value generation logic
- Domain prompt builder
"""

from complyr.data.models import SchemaField, CollectionSchema, DomainSchemas
from complyr.data.generator import (
    _gen_value,
    _gen_string,
    _gen_array,
    _gen_object,
    _build_llm_prompt,
    list_domains,
    DOMAIN_DESCRIPTIONS,
)


class TestSchemaFieldModel:
    def test_full_pii_field(self):
        field = SchemaField(
            name="ssn",
            type="string",
            pii_type="Social Security Number",
            severity="CRITICAL",
            regulation="PCI-DSS 4.0 Req 3.4",
            description="Social Security Number",
            example_value="***-**-1234",
        )
        assert field.name == "ssn"
        assert field.pii_type == "Social Security Number"

    def test_non_pii_field(self):
        field = SchemaField(
            name="_id",
            type="string",
            description="Document UUID",
            example_value="abc123",
        )
        assert field.pii_type is None
        assert field.severity is None
        assert field.regulation is None

    def test_model_serialization(self):
        field = SchemaField(
            name="email",
            type="string",
            pii_type="Email address",
            severity="HIGH",
            regulation="GDPR Art. 4(1)",
            description="Email address",
            example_value="user@example.com",
        )
        d = field.model_dump(exclude={"example_value"})
        assert d["name"] == "email"
        assert "example_value" not in d


class TestCollectionSchemaModel:
    def test_valid_collection(self):
        coll = CollectionSchema(
            collection_name="patients",
            description="Patient records",
            fields=[
                SchemaField(name="_id", type="string", description="UUID", example_value="x"),
                SchemaField(name="ssn", type="string", pii_type="Social Security Number",
                           severity="CRITICAL", regulation="PCI-DSS 4.0 Req 3.4",
                           description="SSN", example_value="***-**-1234"),
            ],
        )
        assert coll.collection_name == "patients"
        assert len(coll.fields) == 2


class TestDomainSchemasModel:
    def test_valid_domain(self):
        domain = DomainSchemas(
            domain="healthcare",
            description="Hospital system",
            collections=[
                CollectionSchema(
                    collection_name="patients",
                    description="Patient records",
                    fields=[
                        SchemaField(name="_id", type="string", description="UUID",
                                   example_value="x"),
                    ],
                ),
            ],
        )
        assert domain.domain == "healthcare"
        assert len(domain.collections) == 1


class TestFakerValueGeneration:
    def test_gen_string_email_field(self):
        field = SchemaField(name="email", type="string", description="Email",
                           example_value="test@test.com")
        val = _gen_string(field)
        assert "@" in val

    def test_gen_string_ssn_field(self):
        field = SchemaField(name="ssn", type="string", pii_type="Social Security Number",
                           severity="CRITICAL", regulation="PCI-DSS 4.0 Req 3.4",
                           description="SSN", example_value="***-**-1234")
        val = _gen_string(field)
        assert val is not None and len(val) > 0

    def test_gen_string_phone_field(self):
        field = SchemaField(name="phone", type="string", description="Phone",
                           example_value="555-0100")
        val = _gen_string(field)
        assert len(val) > 5

    def test_gen_string_name_field(self):
        field = SchemaField(name="full_name", type="string", description="Full name",
                           example_value="John Doe")
        val = _gen_string(field)
        assert " " in val  # first and last name

    def test_gen_string_fallback_to_example(self):
        field = SchemaField(name="unknown_field", type="string", description="Something",
                           example_value="fallback_val")
        val = _gen_string(field)
        assert val == "fallback_val"

    def test_gen_value_int(self):
        field = SchemaField(name="age", type="int", description="Age", example_value="30")
        val = _gen_value(field)
        assert isinstance(val, int)

    def test_gen_value_float(self):
        field = SchemaField(name="score", type="float", description="Score", example_value="1.0")
        val = _gen_value(field)
        assert isinstance(val, float)

    def test_gen_value_bool(self):
        field = SchemaField(name="active", type="bool", description="Active", example_value="true")
        val = _gen_value(field)
        assert isinstance(val, bool)

    def test_gen_value_date(self):
        field = SchemaField(name="created_at", type="date", description="Date", example_value="2024-01-01")
        val = _gen_value(field)
        assert isinstance(val, str)

    def test_gen_array_diagnosis(self):
        field = SchemaField(name="diagnosis_codes", type="array",
                           pii_type="Health information", severity="HIGH",
                           regulation="HIPAA Privacy Rule",
                           description="ICD-10 codes", example_value='["E11.9"]')
        val = _gen_array(field)
        assert isinstance(val, list)
        assert len(val) >= 1

    def test_gen_object_address(self):
        field = SchemaField(name="address", type="object", description="Address",
                           example_value='{"city": "NYC"}')
        val = _gen_object(field)
        assert isinstance(val, dict)
        assert "street" in val
        assert "city" in val

    def test_gen_value_array_type(self):
        field = SchemaField(name="tags", type="array", description="Tags", example_value='["a"]')
        val = _gen_value(field)
        assert isinstance(val, list)

    def test_gen_value_object_type(self):
        field = SchemaField(name="metadata", type="object", description="Metadata",
                           example_value='{"key": "val"}')
        val = _gen_value(field)
        assert isinstance(val, dict)

    def test_pii_field_generates_credit_card(self):
        field = SchemaField(name="credit_card_number", type="string",
                           pii_type="Credit card number", severity="CRITICAL",
                           regulation="PCI-DSS 4.0 Req 3.4",
                           description="Credit card number", example_value="4111-1111-1111-1111")
        val = _gen_string(field)
        assert len(val) > 0

    def test_pii_field_generates_ip(self):
        field = SchemaField(name="ip_address", type="string",
                           pii_type="IP address", severity="MEDIUM",
                           regulation="GDPR Art. 4(1)",
                           description="IP address", example_value="192.168.1.1")
        val = _gen_string(field)
        assert "." in val


class TestListDomains:
    def test_lists_known_domains(self):
        domains = list_domains()
        assert len(domains) >= 6
        assert "healthcare" in domains
        assert "fintech" in domains
        assert "ecommerce" in domains

    def test_matches_description_catalog(self):
        assert set(list_domains()) == set(DOMAIN_DESCRIPTIONS.keys())


class TestPromptBuilder:
    def test_builds_prompt_for_healthcare(self):
        prompt = _build_llm_prompt("healthcare")
        assert "healthcare" in prompt.lower() or "hospital" in prompt.lower()
        assert "mrn" in prompt
        assert "HIPAA" in prompt or "hipaa" in prompt

    def test_builds_prompt_for_fintech(self):
        prompt = _build_llm_prompt("fintech")
        assert "fintech" in prompt.lower() or "financial" in prompt.lower()
        assert "merchant_category_code" in prompt
        assert "PCI" in prompt

    def test_unknown_domain_includes_name(self):
        prompt = _build_llm_prompt("custom_test_domain")
        assert "custom_test_domain" in prompt
