
import streamlit as st

st.set_page_config(
    page_title="INVENTRA",
    page_icon="📦",
    layout="wide"
)

st.title("INVENTRA")
st.subheader("Inventory Intelligence Platform")

st.write(
    "Dynamic inventory optimisation under demand uncertainty."
)

st.divider()

st.header("Upload your sales data")

uploaded_file = st.file_uploader(
    "Upload CSV or Excel file",
    type=["csv", "xlsx"]
)

if uploaded_file:
    st.success("File uploaded successfully!")
