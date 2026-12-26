"""Pick out the parts of an openFDA label to compare. Label text is never changed."""

from typing import NamedTuple

NOT_FOUND = "Not found in this label"

# Headings and fields, in display order.
SECTIONS = [
    (
        "Warnings",
        [
            "boxed_warning",
            "warnings",
            "warnings_and_cautions",
            "contraindications",
            "do_not_use",
            "stop_use",
            "ask_doctor",
            "when_using",
            "precautions",
            "general_precautions",
        ],
    ),
    ("Interactions", ["drug_interactions", "ask_doctor_or_pharmacist"]),
    ("Active ingredient", ["active_ingredient"]),
    ("Uses", ["purpose", "indications_and_usage"]),
    ("Dosage", ["dosage_and_administration"]),
    ("Side effects", ["adverse_reactions"]),
    (
        "Pregnancy",
        [
            "pregnancy_or_breast_feeding",
            "pregnancy",
            "nursing_mothers",
            "lactation",
            "use_in_specific_populations",
        ],
    ),
]

# These sit under "openfda" in a record; set_id and effective_time do not.
OPENFDA_PRODUCT_FIELDS = [
    "brand_name",
    "generic_name",
    "manufacturer_name",
    "product_type",
    "route",
]


class Field(NamedTuple):
    name: str  # openFDA field name, so the source is always clear
    items: list[str]  # text exactly as openFDA gave it


class Section(NamedTuple):
    heading: str
    fields: list[Field]  # only fields this label has; empty means not found


def _read(source: dict, name: str) -> list[str]:
    """Return a field's text items, or an empty list if it is missing or blank."""
    return [item for item in source.get(name) or [] if item.strip()]


def get_product(record: dict) -> dict[str, str]:
    """Return product details, with NOT_FOUND for anything missing."""
    openfda = record.get("openfda") or {}
    product = {
        name: ", ".join(_read(openfda, name)) or NOT_FOUND
        for name in OPENFDA_PRODUCT_FIELDS
    }
    for name in ("set_id", "effective_time"):
        product[name] = record.get(name) or NOT_FOUND
    return product


def get_sections(record: dict) -> list[Section]:
    """Return every section in display order, including those with no fields."""
    sections = []
    for heading, names in SECTIONS:
        fields = [Field(name, _read(record, name)) for name in names]
        fields = [field for field in fields if field.items]
        if heading == "Active ingredient" and not fields:
            substances = _read(record.get("openfda") or {}, "substance_name")
            if substances:
                fields = [Field("openfda.substance_name", substances)]
        sections.append(Section(heading, fields))
    return sections
