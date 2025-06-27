import streamlit as st
import sys
from pathlib import Path
# 1) Find project root (two levels up if running from app_pages/)
root = Path(__file__).resolve().parent.parent
# 2) Ensure it’s first on sys.path
sys.path.insert(0, str(root))

def main():
    st.title("Email Parser Agent")
    text = st.text_area(
        "Paste your email content:",
        value=st.session_state.get("email_content", "")
    )
    if st.button("Submit Email"):
        st.session_state.email_content = text
        st.write("Email content has been captured.")
        st.write(text)

    if st.button("Refresh App"):
        for key in list(st.session_state.keys()):
            del st.session_state[key]
        st.rerun()

if __name__ == "__main__":
    main()