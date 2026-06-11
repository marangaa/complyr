"""Pydantic models for the data generator.

Two company domains: HealthFirst (healthcare, HIPAA) and PayStream (fintech, PCI-DSS).
"""

from pydantic import BaseModel, Field
from typing import Optional


class Address(BaseModel):
    street: str = Field(description="Street address")
    city: str = Field(description="City name")
    state: str = Field(description="State code (2-letter)")
    zip: str = Field(description="ZIP/postal code")


# ── HealthFirst: Healthcare ──────────────────────────────────────────────────

class EmergencyContact(BaseModel):
    name: str = Field(description="Emergency contact full name")
    relationship: str = Field(description="Relationship: spouse, parent, sibling, friend")
    phone: str = Field(description="Emergency contact phone number")


class InsurancePlan(BaseModel):
    provider: str = Field(description="Insurance company name")
    member_id: str = Field(description="Member ID number")
    group_number: str = Field(description="Group/employer number")
    is_primary: bool = Field(description="Whether this is primary insurance")
    effective_date: str = Field(description="Coverage start date (YYYY-MM-DD)")
    expiration_date: str = Field(description="Coverage end date (YYYY-MM-DD)")


class PatientDoc(BaseModel):
    patient_id: str = Field(description="Unique patient identifier, e.g. PAT-0001")
    mrn: str = Field(description="Medical Record Number, e.g. MRN-#####")
    first_name: str = Field(description="Patient first name")
    last_name: str = Field(description="Patient last name")
    date_of_birth: str = Field(description="Date of birth (YYYY-MM-DD)")
    gender: str = Field(description="Gender: Male, Female, Other")
    ssn: str = Field(description="Social Security Number (XXX-XX-XXXX)")
    email: str = Field(description="Email address")
    phone: str = Field(description="Phone number")
    address: Address = Field(description="Home address")
    emergency_contact: EmergencyContact = Field(description="Emergency contact")
    insurance: list[InsurancePlan] = Field(description="Insurance plans (1-2)")
    blood_type: str = Field(description="Blood type: A+, A-, B+, B-, AB+, AB-, O+, O-")
    allergies: list[str] = Field(description="Known allergies")
    is_active: bool = Field(description="Whether patient record is active")


class ProviderDoc(BaseModel):
    provider_id: str = Field(description="Unique provider identifier, e.g. PROV-0001")
    npi: str = Field(description="National Provider Identifier (10 digits)")
    first_name: str = Field(description="Provider first name")
    last_name: str = Field(description="Provider last name")
    specialty: str = Field(description="Medical specialty")
    department: str = Field(description="Hospital department")
    phone: str = Field(description="Provider phone number")
    email: str = Field(description="Provider email address")
    is_active: bool = Field(description="Whether provider is active")


class VitalSigns(BaseModel):
    blood_pressure_systolic: int = Field(description="Systolic BP in mmHg")
    blood_pressure_diastolic: int = Field(description="Diastolic BP in mmHg")
    heart_rate: int = Field(description="Heart rate in bpm")
    temperature: float = Field(description="Body temperature in Fahrenheit")
    oxygen_saturation: int = Field(description="SpO2 percentage")
    recorded_at: str = Field(description="Recording timestamp (YYYY-MM-DDTHH:MM:SS)")


class DiagnosisRef(BaseModel):
    code: str = Field(description="ICD-10 code")
    description: str = Field(description="Diagnosis description")
    type: str = Field(description="primary, secondary, admitting, discharge")


class EncounterDoc(BaseModel):
    encounter_id: str = Field(description="Unique encounter identifier, e.g. ENC-0001")
    patient_id: str = Field(description="Reference to patient_id")
    provider_id: str = Field(description="Reference to provider_id")
    encounter_type: str = Field(description="outpatient, inpatient, emergency, telehealth")
    admit_date: str = Field(description="Admission date (YYYY-MM-DD)")
    discharge_date: Optional[str] = Field(default=None, description="Discharge date (YYYY-MM-DD)")
    chief_complaint: str = Field(description="Patient-reported reason for visit")
    diagnoses: list[DiagnosisRef] = Field(description="Diagnoses (1-3)")
    vitals: VitalSigns = Field(description="Vital signs at visit")
    facility_name: str = Field(description="Facility/clinic name")
    department: str = Field(description="Department name")


class ConditionDoc(BaseModel):
    condition_id: str = Field(description="Unique condition identifier, e.g. COND-0001")
    patient_id: str = Field(description="Reference to patient_id")
    encounter_id: str = Field(description="Reference to encounter_id")
    icd_code: str = Field(description="ICD-10-CM code")
    description: str = Field(description="Condition description")
    status: str = Field(description="active, chronic, resolved, remission")
    severity: str = Field(description="mild, moderate, severe")
    onset_date: str = Field(description="Date of onset (YYYY-MM-DD)")
    recorded_date: str = Field(description="Date recorded (YYYY-MM-DD)")


class MedicationDoc(BaseModel):
    medication_id: str = Field(description="Unique medication identifier, e.g. MED-0001")
    patient_id: str = Field(description="Reference to patient_id")
    encounter_id: str = Field(description="Reference to encounter_id")
    prescribed_by: str = Field(description="Reference to provider_id")
    medication_name: str = Field(description="Medication brand/generic name")
    rxnorm_code: str = Field(description="RxNorm concept code")
    dosage: str = Field(description="Dosage e.g. 500mg")
    frequency: str = Field(description="once daily, twice daily, as needed")
    route: str = Field(description="oral, IV, topical, subcutaneous")
    start_date: str = Field(description="Start date (YYYY-MM-DD)")
    end_date: Optional[str] = Field(default=None, description="End date (YYYY-MM-DD)")
    status: str = Field(description="active, discontinued, completed")


class ObservationDoc(BaseModel):
    observation_id: str = Field(description="Unique observation identifier, e.g. OBS-0001")
    patient_id: str = Field(description="Reference to patient_id")
    encounter_id: str = Field(description="Reference to encounter_id")
    category: str = Field(description="vital_signs, lab_results, imaging")
    loinc_code: str = Field(description="LOINC code")
    loinc_display: str = Field(description="LOINC display name")
    result_value: str = Field(description="Result value with unit, e.g. 98.6 F")
    reference_range: str = Field(description="Normal reference range, e.g. 97.0-99.0 F")
    interpretation: str = Field(description="normal, high, low, critically_high, critically_low")
    status: str = Field(description="registered, preliminary, final, amended, cancelled")
    performed_at: str = Field(description="When observation was performed (YYYY-MM-DDTHH:MM:SS)")
    resulted_at: str = Field(description="When result was finalized (YYYY-MM-DDTHH:MM:SS)")


class ImmunizationDoc(BaseModel):
    immunization_id: str = Field(description="Unique immunization identifier, e.g. IMM-0001")
    patient_id: str = Field(description="Reference to patient_id")
    encounter_id: str = Field(description="Reference to encounter_id")
    vaccine_code: str = Field(description="CVX vaccine code")
    vaccine_name: str = Field(description="Vaccine name")
    manufacturer: str = Field(description="Manufacturer name")
    lot_number: str = Field(description="Lot/batch number")
    dose_quantity: str = Field(description="Dose amount, e.g. 0.5 mL")
    administration_date: str = Field(description="Date administered (YYYY-MM-DD)")
    administered_by: str = Field(description="Reference to provider_id")
    route: str = Field(description="IM, Subcutaneous, Oral, Intranasal")


class AllergyDoc(BaseModel):
    allergy_id: str = Field(description="Unique allergy identifier, e.g. ALG-0001")
    patient_id: str = Field(description="Reference to patient_id")
    encounter_id: str = Field(description="Reference to encounter_id")
    allergen: str = Field(description="Allergen name, e.g. Penicillin")
    category: str = Field(description="medication, food, environment, biologic")
    severity: str = Field(description="mild, moderate, severe")
    reaction: str = Field(description="Reaction description, e.g. rash, anaphylaxis")
    status: str = Field(description="active, inactive, resolved")
    onset_date: str = Field(description="Date of first reaction (YYYY-MM-DD)")
    recorded_date: str = Field(description="Date recorded (YYYY-MM-DD)")


class ImagingDoc(BaseModel):
    imaging_id: str = Field(description="Unique imaging identifier, e.g. IMG-0001")
    patient_id: str = Field(description="Reference to patient_id")
    encounter_id: str = Field(description="Reference to encounter_id")
    study_description: str = Field(description="Study description")
    modality: str = Field(description="CT, MR, XR, US, NM, PET")
    body_site: str = Field(description="Anatomical site")
    ordered_by: str = Field(description="Reference to provider_id")
    performed_by: str = Field(description="Reference to provider_id (radiologist)")
    status: str = Field(description="ordered, scheduled, completed, cancelled")
    ordered_date: str = Field(description="Date ordered (YYYY-MM-DD)")
    performed_date: Optional[str] = Field(default=None, description="Date performed (YYYY-MM-DD)")
    findings: str = Field(description="Radiology findings summary")


class ClaimLineItem(BaseModel):
    sequence: int = Field(description="Line item sequence number")
    procedure_code: str = Field(description="CPT/HCPCS code")
    description: str = Field(description="Service description")
    quantity: int = Field(description="Number of units")
    amount: float = Field(description="Charge amount")


class ClaimDoc(BaseModel):
    claim_id: str = Field(description="Unique claim identifier, e.g. CLM-0001")
    patient_id: str = Field(description="Reference to patient_id")
    encounter_id: str = Field(description="Reference to encounter_id")
    provider_id: str = Field(description="Reference to provider_id (billing provider)")
    claim_type: str = Field(description="institutional, professional, pharmacy")
    status: str = Field(description="submitted, approved, denied, paid")
    total_amount: float = Field(description="Total claim amount")
    paid_amount: Optional[float] = Field(default=0.0, description="Amount paid")
    service_start: str = Field(description="Service period start (YYYY-MM-DD)")
    service_end: str = Field(description="Service period end (YYYY-MM-DD)")
    submitted_date: str = Field(description="Date submitted (YYYY-MM-DD)")
    paid_date: Optional[str] = Field(default=None, description="Date paid (YYYY-MM-DD)")
    line_items: list[ClaimLineItem] = Field(description="Claim line items (1-3)")
    diagnosis_codes: list[str] = Field(description="ICD-10 codes on claim")


# ── PayStream: Fintech ───────────────────────────────────────────────────────

class CustomerDoc(BaseModel):
    customer_id: str = Field(description="Unique customer ID, e.g. CUST-0001")
    first_name: str = Field(description="First name")
    last_name: str = Field(description="Last name")
    email: str = Field(description="Email address")
    phone: str = Field(description="Phone number")
    ssn_tin: str = Field(description="SSN or Tax ID Number (XXX-XX-XXXX or XX-XXXXXXX)")
    date_of_birth: str = Field(description="Date of birth (YYYY-MM-DD)")
    address: Address = Field(description="Billing address")
    created_at: str = Field(description="Account creation date (YYYY-MM-DD)")
    is_active: bool = Field(description="Whether account is active")


class AccountDoc(BaseModel):
    account_id: str = Field(description="Unique account ID, e.g. ACCT-0001")
    customer_id: str = Field(description="Reference to customers.customer_id")
    account_type: str = Field(description="checking, savings, credit_card, money_market, loan")
    account_number: str = Field(description="Masked account number, e.g. ****1234")
    routing_number: str = Field(description="ABA routing number (9 digits)")
    balance: float = Field(description="Current balance in USD")
    currency: str = Field(description="ISO 4217 currency code, e.g. USD, EUR")
    opened_date: str = Field(description="Date account was opened (YYYY-MM-DD)")
    status: str = Field(description="active, frozen, closed")


class TransactionDoc(BaseModel):
    transaction_id: str = Field(description="Unique transaction ID, e.g. TXN-0001")
    account_id: str = Field(description="Reference to accounts.account_id")
    customer_id: str = Field(description="Reference to customers.customer_id")
    transaction_type: str = Field(description="purchase, withdrawal, deposit, transfer, refund, fee")
    amount: float = Field(description="Transaction amount in USD")
    currency: str = Field(description="ISO 4217 currency code")
    merchant: str = Field(description="Merchant name or description")
    status: str = Field(description="pending, completed, failed, reversed")
    timestamp: str = Field(description="Transaction timestamp (YYYY-MM-DDTHH:MM:SS)")


class PaymentMethodDoc(BaseModel):
    payment_method_id: str = Field(description="Unique payment method ID, e.g. PMT-0001")
    customer_id: str = Field(description="Reference to customers.customer_id")
    method_type: str = Field(description="credit_card, debit_card, bank_account, digital_wallet")
    card_number: str = Field(description="Masked card number, e.g. ****-****-****-1234")
    card_brand: str = Field(description="Visa, Mastercard, Amex, Discover")
    expiration_date: str = Field(description="Expiration date (MM/YY)")
    cardholder_name: str = Field(description="Name on card")
    billing_address: Address = Field(description="Billing address")
    is_default: bool = Field(description="Whether this is the default payment method")
