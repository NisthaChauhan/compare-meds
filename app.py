"""compare-meds: show two medicines' FDA labels side by side."""

import streamlit as st

from fda_client import OTC, PRESCRIPTION, FDAError, search_labels
from search import MiniLM, build_index, find_matches
from sections import NOT_FOUND, get_product, get_sections

DISCLAIMER = "Demo project, not medical advice."
MISSING_NOTE = (
    f'"{NOT_FOUND}" means this label has no text in that field. It does not tell you '
    "anything about risk, and the topic may be covered in another section."
)
QUESTION_NOTE = (
    "Finds the closest label text and shows it word for word. It does not answer the "
    "question, and it can miss relevant text or show unrelated text. "
    "Do not enter patient information."
)
DAILYMED_URL = "https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid="
PRODUCT_TYPES = {"All": None, "Over-the-counter": OTC, "Prescription": PRESCRIPTION}
PRODUCT_LABELS = {
    "brand_name": "Brand name",
    "generic_name": "Generic name",
    "manufacturer_name": "Manufacturer",
    "product_type": "Product type",
    "route": "Route",
    "effective_time": "Label effective date",
    "set_id": "Label ID (set_id)",
}


@st.cache_data(ttl=3600, max_entries=100, show_spinner="Searching openFDA...")
def cached_search(name, product_type):
    return search_labels(name, product_type)


@st.cache_resource(show_spinner="Loading the search model...")
def load_model():
    return MiniLM()


# Only the label is part of the cache key. Questions are never cached.
@st.cache_resource(ttl=3600, max_entries=50, show_spinner="Reading the label...")
def cached_index(record, _model):
    return build_index(record, _model)


def format_date(value):
    """Show openFDA's YYYYMMDD dates as YYYY-MM-DD."""
    if len(value) == 8 and value.isdigit():
        return f"{value[:4]}-{value[4:6]}-{value[6:]}"
    return value


def field_heading(name):
    if name == "openfda.substance_name":
        return "Substance name (from openFDA product data)"
    return name.replace("_", " ").capitalize()


def describe_option(record):
    """One picker line. The short label ID separates products that look alike."""
    product = get_product(record)
    parts = [
        product["brand_name"],
        product["generic_name"],
        product["manufacturer_name"],
        product["route"],
        format_date(product["effective_time"]),
    ]
    if product["set_id"] != NOT_FOUND:
        parts.append(product["set_id"][:8])
    return " | ".join(part for part in parts if part != NOT_FOUND)


def short_name(record):
    """Name shown above each section. Some labels have no brand name."""
    product = get_product(record)
    if product["brand_name"] != NOT_FOUND:
        return product["brand_name"]
    return product["generic_name"]


def is_same_label(first, second):
    return bool(first and second) and first.get("set_id") == second.get("set_id")


def choose_label(number):
    """Draw one search box and picker. Return the chosen label, or None."""
    name = st.text_input(
        f"Medicine {number}", placeholder="Brand or generic name", key=f"name_{number}"
    ).strip()
    type_choice = st.radio(
        "Product type", PRODUCT_TYPES, horizontal=True, key=f"type_{number}"
    )
    if not name:
        return None

    try:
        result = cached_search(name, PRODUCT_TYPES[type_choice])
    except (FDAError, ValueError) as error:
        st.error(str(error))
        return None

    if not result.records:
        hint = "No match found. Check the spelling or try the generic name."
        if type_choice != "All":
            hint += " You can also set Product type to All."
        st.info(hint)
        st.caption("Some labels in openFDA have no name data, so search can miss them.")
        return None

    if result.total > len(result.records):
        st.caption(
            f"Showing the first {len(result.records)} of {result.total:,} matches. "
            "Type a more specific name to narrow the list."
        )
    else:
        st.caption(f"Matches: {result.total}")

    # Nothing is preselected: the first match is often a combination product.
    # The search is part of the key so that a new search clears the old choice.
    choice = st.selectbox(
        f"Product {number}",
        range(len(result.records)),
        index=None,
        format_func=lambda i: describe_option(result.records[i]),
        placeholder="Choose a product",
        key=f"product_{number}_{type_choice}_{name}",
    )
    return None if choice is None else result.records[choice]


# Label text goes through st.text, which shows it literally. st.write would treat
# characters such as * and < as formatting and change what the reader sees.
def show_product(record):
    product = get_product(record)
    product["effective_time"] = format_date(product["effective_time"])
    for name, label in PRODUCT_LABELS.items():
        st.text(f"{label}: {product[name]}")
    if product["set_id"] != NOT_FOUND:
        st.link_button("Open the full label on DailyMed", DAILYMED_URL + product["set_id"])
        st.caption("DailyMed may show a newer version than the text below.")


def show_section(record, section):
    st.text(short_name(record))
    if not section.fields:
        st.info(NOT_FOUND)
    for field in section.fields:
        st.markdown(f"**{field_heading(field.name)}**")
        for item in field.items:
            st.text(item)


def show_matches(record, question, model):
    st.text(short_name(record))
    matches = find_matches(question, cached_index(record, model), model)
    if not matches:
        st.info("No close match found. Check the full label.")
    for match in matches:
        passage = match.passage
        with st.container(border=True):
            names = ", ".join(field_heading(name) for name in passage.fields)
            st.markdown(f"**{names}**")
            if passage.lead_in:
                st.text(passage.lead_in)
                st.caption("Part of a long passage. Its opening words are shown above.")
            st.text(passage.text)


def show_question_box(records):
    question = st.text_input(
        "Ask the label (optional)",
        placeholder="For example: Can I take this with food?",
        max_chars=300,
        key="question",
    ).strip()
    st.caption(QUESTION_NOTE)
    if not question:
        return
    if not any(records):
        st.info("Choose a product to search its label.")
        return

    # The comparison must keep working whatever goes wrong with the model.
    try:
        model = load_model()
    except Exception:
        st.error("The label search could not start. The comparison still works.")
        return

    st.header("Closest label text", divider="gray")
    for record, column in zip(records, st.columns(2, gap="large")):
        with column:
            if record:
                try:
                    show_matches(record, question, model)
                except ValueError as error:
                    st.error(str(error))


st.set_page_config(page_title="compare-meds", layout="wide")

st.title("compare-meds")
st.warning(DISCLAIMER)
st.write("Compare the FDA labels of two medicines side by side.")

records = []
for number, column in enumerate(st.columns(2, gap="large"), start=1):
    with column:
        records.append(choose_label(number))

show_question_box(records)

if any(records):
    if is_same_label(*records):
        st.info("Both sides show the same label.")
    st.caption(MISSING_NOTE)

    st.header("Product", divider="gray")
    for record, column in zip(records, st.columns(2, gap="large")):
        with column:
            if record:
                show_product(record)

    # One row of columns per section keeps the two labels lined up.
    all_sections = [get_sections(record or {}) for record in records]
    for pair in zip(*all_sections):
        st.header(pair[0].heading, divider="gray")
        for record, section, column in zip(records, pair, st.columns(2, gap="large")):
            with column:
                if record:
                    show_section(record, section)
