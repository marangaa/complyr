"""Tests for the data generator module — Pydantic models, prompt building,
cross-reference fixing, and Gemini batch generation.
"""

import os
from unittest.mock import MagicMock, patch

import pytest
from pydantic import ValidationError

from complyr.data.generator import (
    COMPANIES,
    CROSS_REF_FIELDS,
    ID_FIELD,
    _build_prompt,
    _fix_cross_references,
    _generate_batch,
    generate_dataset,
)
from complyr.data.models import (
    AccountDoc,
    Address,
    AllergyDoc,
    ClaimDoc,
    ConditionDoc,
    CustomerDoc,
    EmergencyContact,
    EncounterDoc,
    ImagingDoc,
    ImmunizationDoc,
    InsurancePlan,
    MedicationDoc,
    ObservationDoc,
    PatientDoc,
    PaymentMethodDoc,
    ProviderDoc,
    TransactionDoc,
    VitalSigns,
)


class TestPatientDocModel:
    def test_valid_patient(self):
        p = PatientDoc(
            patient_id="PAT-0001",
            mrn="MRN-12345",
            first_name="Alice",
            last_name="Smith",
            date_of_birth="1985-03-15",
            gender="Female",
            ssn="123-45-6789",
            email="alice@example.com",
            phone="555-0100",
            address=Address(street="123 Main St", city="Portland",
                          state="OR", zip="97201"),
            emergency_contact=EmergencyContact(name="Bob Smith",
                relationship="spouse", phone="555-0199"),
            insurance=[
                InsurancePlan(provider="Blue Cross", member_id="MEM001",
                            group_number="GRP001", is_primary=True,
                            effective_date="2024-01-01",
                            expiration_date="2025-01-01"),
            ],
            blood_type="O+",
            allergies=["Penicillin"],
            is_active=True,
        )
        assert p.patient_id == "PAT-0001"
        assert p.ssn == "123-45-6789"

    def test_invalid_missing_required(self):
        with pytest.raises(ValidationError):
            PatientDoc()

    def test_missing_all_required_raises(self):
        with pytest.raises(ValidationError):
            PatientDoc()

    def test_model_dump_roundtrip(self):
        p = PatientDoc(
            patient_id="PAT-0003", mrn="MRN-88888",
            first_name="Bob", last_name="Jones",
            date_of_birth="1990-07-20", gender="Male",
            ssn="987-65-4321", email="bob@example.com",
            phone="555-0200",
            address=Address(street="456 Oak Ave", city="Seattle",
                          state="WA", zip="98101"),
            emergency_contact=EmergencyContact(name="Jane Jones",
                relationship="sibling", phone="555-0299"),
            insurance=[], blood_type="A-", allergies=[], is_active=True,
        )
        d = p.model_dump()
        assert d["first_name"] == "Bob"
        assert d["address"]["city"] == "Seattle"


class TestProviderDocModel:
    def test_valid_provider(self):
        p = ProviderDoc(
            provider_id="PROV-0001", npi="1234567890",
            first_name="Carol", last_name="Williams",
            specialty="Cardiology", department="Cardiovascular Medicine",
            phone="555-0300", email="cwilliams@hospital.org",
            is_active=True,
        )
        assert p.npi == "1234567890"


class TestEncounterDocModel:
    def test_valid_encounter(self):
        e = EncounterDoc(
            encounter_id="ENC-0001", patient_id="PAT-0001",
            provider_id="PROV-0001", encounter_type="outpatient",
            admit_date="2025-06-01", chief_complaint="Chest pain",
            diagnoses=[{"code": "I10", "description": "Hypertension",
                       "type": "primary"}],
            vitals=VitalSigns(blood_pressure_systolic=130,
                            blood_pressure_diastolic=85,
                            heart_rate=72, temperature=98.6,
                            oxygen_saturation=98,
                            recorded_at="2025-06-01T10:30:00"),
            facility_name="General Hospital", department="Cardiology",
        )
        assert e.encounter_type == "outpatient"


HF = COMPANIES["healthfirst"]["collections"]
PS = COMPANIES["paystream"]["collections"]


class TestConfigStructures:
    def test_all_collections_have_id_field(self):
        for name, _, _, _ in HF + PS:
            assert name in ID_FIELD, f"Missing ID_FIELD for {name}"

    def test_all_deps_have_cross_ref_fields(self):
        for name, _, _, deps in HF + PS:
            for dep in deps:
                assert dep in CROSS_REF_FIELDS, f"Missing CROSS_REF_FIELDS for dep {dep}"

    def test_all_models_importable(self):
        healthfirst_models = [PatientDoc, ProviderDoc, EncounterDoc, ConditionDoc,
                              MedicationDoc, ObservationDoc, ImmunizationDoc, AllergyDoc,
                              ImagingDoc, ClaimDoc]
        paystream_models = [CustomerDoc, AccountDoc, TransactionDoc, PaymentMethodDoc]
        assert len(healthfirst_models) == 10
        assert len(paystream_models) == 4

    def total_docs_above_2000(self):
        total = sum(count for _, _, count, _ in HF)
        assert total >= 2000

    def test_collection_order_respects_deps(self):
        for company, cfg in COMPANIES.items():
            names = [name for name, _, _, _ in cfg["collections"]]
            for name, _, _, deps in cfg["collections"]:
                for dep in deps:
                    assert names.index(dep) < names.index(name), (
                        f"[{company}] {dep} must come before {name}"
                    )


class TestBuildPrompt:
    def test_builds_for_independent_collection(self):
        prompt = _build_prompt("healthfirst", "patients", 20, {})
        assert "EXACTLY 20" in prompt
        assert "PAT-0001" in prompt

    def test_builds_with_dep_ids(self):
        dep_ids = {"patients": {"PAT-0001", "PAT-0002", "PAT-0003"}}
        prompt = _build_prompt("healthfirst", "encounters", 10, dep_ids)
        assert "EXACTLY 10" in prompt
        assert "PAT-0001" in prompt

    def test_builds_with_range_hint(self):
        many_ids = {f"PAT-{i:04d}" for i in range(1, 101)}
        prompt = _build_prompt("healthfirst", "encounters", 20, {"patients": many_ids})
        assert "PAT-0001" in prompt
        assert "PAT-0100" in prompt
        assert "range" in prompt.lower()

    def test_instruction_for_each_collection(self):
        for company, cfg in COMPANIES.items():
            names = [name for name, _, _, _ in cfg["collections"]]
            for name in names:
                prompt = _build_prompt(company, name, 5, {})
                assert name in prompt.lower() or name[:-1] in prompt.lower()

    def test_builds_for_paystream(self):
        prompt = _build_prompt("paystream", "customers", 10, {})
        assert "EXACTLY 10" in prompt
        assert "CUST-0001" in prompt


class TestFixCrossReferences:
    def test_fixes_invalid_patient_ref(self):
        docs = [{"patient_id": "PAT-9999"}]
        dep_ids = {"patients": {"PAT-0001", "PAT-0002"}}
        result = _fix_cross_references(docs, dep_ids)
        assert result[0]["patient_id"] in {"PAT-0001", "PAT-0002"}

    def test_keeps_valid_ref(self):
        docs = [{"patient_id": "PAT-0001"}]
        dep_ids = {"patients": {"PAT-0001"}}
        result = _fix_cross_references(docs, dep_ids)
        assert result[0]["patient_id"] == "PAT-0001"

    def test_fixes_provider_ref(self):
        docs = [{"provider_id": "PROV-9999"}]
        dep_ids = {"providers": {"PROV-0001"}}
        result = _fix_cross_references(docs, dep_ids)
        assert result[0]["provider_id"] == "PROV-0001"

    def test_handles_empty_deps(self):
        docs = [{"patient_id": "PAT-0001"}]
        result = _fix_cross_references(docs, {})
        assert result[0]["patient_id"] == "PAT-0001"

    def test_handles_multidoc(self):
        docs = [
            {"patient_id": "PAT-9999", "provider_id": "PROV-9999"},
            {"patient_id": "PAT-0001", "provider_id": "PROV-0001"},
        ]
        dep_ids = {"patients": {"PAT-0001"}, "providers": {"PROV-0001"}}
        result = _fix_cross_references(docs, dep_ids)
        assert result[0]["patient_id"] == "PAT-0001"
        assert result[0]["provider_id"] == "PROV-0001"
        assert result[1]["patient_id"] == "PAT-0001"
        assert result[1]["provider_id"] == "PROV-0001"


class TestGenerateBatch:
    def test_generate_batch_success(self):
        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_response.parsed = [
            PatientDoc(
                patient_id="PAT-0001", mrn="MRN-12345",
                first_name="A", last_name="B",
                date_of_birth="2000-01-01", gender="Female",
                ssn="111-11-1111", email="a@b.com", phone="555-0000",
                address=Address(street="1 St", city="C", state="CA", zip="90001"),
                emergency_contact=EmergencyContact(name="N", relationship="parent", phone="555-0001"),
                insurance=[], blood_type="O+", allergies=[], is_active=True,
            ),
        ]
        mock_client.models.generate_content.return_value = mock_response

        result = _generate_batch(mock_client, PatientDoc, "test prompt")
        assert len(result) == 1
        assert result[0]["patient_id"] == "PAT-0001"

    def test_generate_batch_empty_parsed(self):
        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_response.parsed = None
        mock_client.models.generate_content.return_value = mock_response

        with pytest.raises(RuntimeError, match="empty"):
            _generate_batch(mock_client, PatientDoc, "test")

    def test_generate_batch_uses_list_type(self):
        """Verify response_schema is list[ModelCls]."""
        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_response.parsed = []
        mock_client.models.generate_content.return_value = mock_response

        _generate_batch(mock_client, PatientDoc, "prompt")
        call_config = mock_client.models.generate_content.call_args[1]["config"]
        schema = call_config["response_schema"]
        # Should be either a list type or GenericAlias
        assert type(schema).__name__ in ("list", "GenericAlias") or "list" in repr(schema)

    def test_generate_batch_response_schema_is_list_of_model(self):
        """Verify the response_schema passed to Gemini is list[PatientDoc]."""
        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_response.parsed = []
        mock_client.models.generate_content.return_value = mock_response

        _generate_batch(mock_client, PatientDoc, "prompt")
        schema = mock_client.models.generate_content.call_args[1]["config"]["response_schema"]

        import types as builtin_types
        assert isinstance(schema, builtin_types.GenericAlias)
        assert schema.__origin__ is list
        assert schema.__args__[0] is PatientDoc


class TestGenerateDataset:
    @patch("complyr.data.generator._create_client")
    def test_minimal_generate_calls_create_client(self, mock_create):
        mock_client = MagicMock()
        mock_create.return_value = mock_client
        mock_response = MagicMock()
        mock_response.parsed = []
        mock_client.models.generate_content.return_value = mock_response

        result = generate_dataset(company="healthfirst", num_root=5, output_dir=None)
        assert isinstance(result, dict)
        mock_create.assert_called_once()

    @patch("complyr.data.generator._create_client")
    def test_scale_by_patients(self, mock_create):
        mock_client = MagicMock()
        mock_create.return_value = mock_client
        mock_response = MagicMock()
        mock_response.parsed = []
        mock_client.models.generate_content.return_value = mock_response

        result = generate_dataset(company="healthfirst", num_root=20, output_dir=None)
        assert len(result) > 0

    def test_unknown_company_raises(self):
        with pytest.raises(ValueError, match="Unknown company"):
            generate_dataset(company="nonexistent")


class TestCreateClient:
    def test_no_auth_raises_error(self):
        with patch.dict(os.environ, {}, clear=True):
            from complyr.data.generator import _create_client
            with pytest.raises(RuntimeError, match="No auth"):
                _create_client()

    def test_vertex_missing_project(self):
        with patch.dict(os.environ, {
            "GOOGLE_GENAI_USE_VERTEXAI": "true",
        }, clear=True):
            with pytest.raises(RuntimeError, match="GOOGLE_CLOUD_PROJECT"):
                from complyr.data.generator import _create_client
                _create_client()


class TestPayStreamModels:
    def test_valid_customer(self):
        c = CustomerDoc(
            customer_id="CUST-0001", first_name="Jane", last_name="Doe",
            email="jane@example.com", phone="555-0100",
            ssn_tin="123-45-6789", date_of_birth="1990-01-15",
            address=Address(street="100 Market St", city="San Francisco", state="CA", zip="94105"),
            created_at="2023-06-15", is_active=True,
        )
        assert c.customer_id == "CUST-0001"
        assert c.ssn_tin == "123-45-6789"

    def test_valid_account(self):
        a = AccountDoc(
            account_id="ACCT-0001", customer_id="CUST-0001",
            account_type="checking", account_number="****1234",
            routing_number="021000021", balance=5432.10,
            currency="USD", opened_date="2023-06-16", status="active",
        )
        assert a.currency == "USD"

    def test_valid_transaction(self):
        t = TransactionDoc(
            transaction_id="TXN-0001", account_id="ACCT-0001", customer_id="CUST-0001",
            transaction_type="purchase", amount=29.99, currency="USD",
            merchant="Amazon", status="completed", timestamp="2025-06-01T14:30:00",
        )
        assert t.merchant == "Amazon"

    def test_valid_payment_method(self):
        p = PaymentMethodDoc(
            payment_method_id="PMT-0001", customer_id="CUST-0001",
            method_type="credit_card", card_number="****-****-****-4567",
            card_brand="Visa", expiration_date="12/27", cardholder_name="Jane Doe",
            billing_address=Address(street="100 Market St", city="San Francisco", state="CA", zip="94105"),
            is_default=True,
        )
        assert p.card_brand == "Visa"
