"""Pydantic models for structured schema generation using Gemini response_schema.

These models define the output format when we ask Gemini to generate
realistic MongoDB schemas per domain. The models are passed directly
as `response_schema` to client.models.generate_content(), and Gemini
returns validated instances via response.parsed.
"""

from pydantic import BaseModel, Field
from typing import Optional


class SchemaField(BaseModel):
    """A single field in a MongoDB collection."""
    name: str = Field(description="MongoDB field name (snake_case)")
    type: str = Field(description="BSON type: string, int, float, bool, date, array, object, mixed")
    pii_type: Optional[str] = Field(
        default=None,
        description="PII category if this field contains sensitive data. One of: "
                    "Email address, Phone number, Social Security Number, "
                    "Credit card number, Passport number, Driver's license number, "
                    "Bank account number, Tax ID / EIN, National ID, "
                    "Physical address, Date of birth, IP address, Personal name, "
                    "Credential / secret, Health information, Financial data, "
                    "Biometric data, or null if not PII",
    )
    severity: Optional[str] = Field(
        default=None,
        description="CRITICAL, HIGH, MEDIUM, or null if not PII",
    )
    regulation: Optional[str] = Field(
        default=None,
        description="Applicable regulation if PII. Examples: "
                    "GDPR Art. 4(1), CCPA §1798.140, PCI-DSS 4.0 Req 3.4, "
                    "HIPAA Privacy Rule, GDPR Art. 87, or null",
    )
    description: str = Field(description="What this field stores in plain English")
    example_value: str = Field(description="A realistic example value for this field")


class CollectionSchema(BaseModel):
    """A single MongoDB collection with its fields."""
    collection_name: str = Field(description="MongoDB collection name (snake_case, plural)")
    description: str = Field(description="What this collection stores")
    fields: list[SchemaField] = Field(description="Fields in this collection, 15-25 fields")


class DomainSchemas(BaseModel):
    """Complete schema definition for a domain, with multiple collections."""
    domain: str = Field(description="Domain name: healthcare, fintech, ecommerce, hr, education, government")
    description: str = Field(description="Description of this domain and what kind of data it handles")
    collections: list[CollectionSchema] = Field(
        description="Collections in this domain (2-4 collections)"
    )
