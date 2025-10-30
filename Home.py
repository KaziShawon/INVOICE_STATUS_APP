import streamlit as st

# Page config
st.set_page_config(
    page_title="AP Invoice Agent | Gildan",
    initial_sidebar_state="auto",
    layout="wide"
)

# Define pages for navigation
home = st.Page("pages/home_page.py", title="Home", icon="🏠", default=True)
email_agent = st.Page("pages/email_agent.py", title="Email Agent", icon="📧")
code_search = st.Page("pages/code_based_search.py", title="Code Based Search", icon="🔍")
supplier_search = st.Page("pages/supplier_name_search.py", title="Supplier Name Search", icon="🏭")

# Configure navigation with nested structure
pg = st.navigation({
    "Home": [home],
    "AI Tools": [email_agent],
    "Manual Search": [code_search, supplier_search]
})

# Run the selected page
pg.run()