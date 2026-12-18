"""Streamlit demo UI for the document extraction API."""

from __future__ import annotations

import os

import httpx
import streamlit as st

DEFAULT_API_URL = os.getenv("EXTRACT_API_URL", "http://127.0.0.1:8000")
DOCUMENT_TYPES = ("auto", "email", "invoice", "job_post")

st.set_page_config(page_title="Document Extractor", layout="wide")
st.title("Document Extractor")
st.caption("Paste messy invoice, email, or job-post text and extract structured fields.")

api_url = st.sidebar.text_input("API base URL", value=DEFAULT_API_URL).rstrip("/")
st.sidebar.markdown("The UI calls `POST /extract` on the FastAPI service.")

text = st.text_area(
    "Messy document text",
    height=280,
    placeholder="Paste an invoice, email, or job post here...",
)
document_type = st.selectbox("Document type", DOCUMENT_TYPES, index=0)
extract_clicked = st.button("Extract", type="primary")

if extract_clicked:
    if not text.strip():
        st.error("Paste some text before extracting.")
    else:
        try:
            with st.spinner("Extracting..."):
                response = httpx.post(
                    f"{api_url}/extract",
                    json={"text": text, "document_type": document_type},
                    timeout=90.0,
                )
        except httpx.RequestError as exc:
            st.error(f"Could not reach the extraction API at {api_url}: {exc}")
        else:
            if response.status_code != 200:
                detail = response.json().get("detail", response.text)
                st.error(f"Extraction failed ({response.status_code}): {detail}")
            else:
                payload = response.json()
                st.subheader("Detected document type")
                st.badge(payload["document_type"], color="blue")

                st.subheader("Extracted data")
                st.json(payload["data"], expanded=True)

                st.subheader("Missing fields")
                missing_fields = payload.get("missing_fields") or []
                if missing_fields:
                    st.warning("Some fields were not explicitly present in the source text.")
                    badges = " ".join(
                        f":orange-badge[⚠ {field}]" for field in missing_fields
                    )
                    st.markdown(badges)
                else:
                    st.success("No missing fields.")
