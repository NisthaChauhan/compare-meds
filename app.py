"""compare-meds: show two medicines' FDA labels side by side."""

import streamlit as st

DISCLAIMER = "Demo project, not medical advice."

st.set_page_config(page_title="compare-meds", layout="wide")

st.title("compare-meds")
st.warning(DISCLAIMER)
st.write("Compare the FDA labels of two medicines side by side.")
