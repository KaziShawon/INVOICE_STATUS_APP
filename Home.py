import streamlit as st
import os
import sys
from utils.auth_utils import get_authenticated_user_email, get_user_details

# Page configuration
st.set_page_config(
    page_title="AP Invoice Agent | Gildan",
    initial_sidebar_state="auto",
    layout="wide"
)

# ============================================================================
# AUTHENTICATION - Azure Easy Auth via /.auth/me endpoint
# ============================================================================
user_email = get_authenticated_user_email()

if not user_email:
    st.error("⚠️ Unable to identify user")
    st.info("""
    **Azure Setup Required:**
    1. Enable Authentication in Azure Portal
    2. Configure Microsoft (Entra ID) provider
    3. Enable Token Store
    4. Set 'Require authentication' for all requests
    5. Configure user group access in Entra ID
    """)
    st.stop()

# Get detailed user information
user_details = get_user_details()

# Store in session state for cross-page access
st.session_state['user_email'] = user_email
st.session_state['user_details'] = user_details

# ============================================================================
# DEVELOPMENT MODE INDICATOR
# ============================================================================
if sys.platform == 'win32' and os.getenv("DEV_MODE") == "true":
    st.warning("⚠️ **Development Mode**")

# ============================================================================
# SIDEBAR - User Information
# ============================================================================
with st.sidebar:
    st.write(f"👤 **{user_email}**")
    
    # User details - email only
    with st.expander("User Details"):
        st.write(f"**Email:** {user_email}")
    
    st.divider()

# ============================================================================
# NAVIGATION - Multi-page structure
# ============================================================================
home = st.Page("pages/home_page.py", title="Home", icon="🏠", default=True)
email_agent = st.Page("pages/email_agent.py", title="Email Agent", icon="📧")
code_search = st.Page("pages/code_based_search.py", title="Invoice Search", icon="🔍")
supplier_search = st.Page("pages/supplier_name_search.py", title="Supplier Search", icon="🏭")

pg = st.navigation({
    "Home": [home],
    "AI Tools": [email_agent],
    "Manual Search": [code_search, supplier_search]
})

# Run selected page
pg.run()