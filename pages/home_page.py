import base64
import streamlit as st
from pathlib import Path

# Function to convert SVG to base64
def get_base64_svg(svg_path):
    with open(svg_path, "r") as f:
        svg_content = f.read()
    return base64.b64encode(svg_content.encode()).decode()

# Custom CSS for Gildan branding
st.markdown("""
    <style>
    /* Gildan Blue Theme */
    :root {
        --gildan-blue: #1864ab;
        --gildan-blue-light: #339af0;
        --gildan-blue-dark: #0a2844;
    }
    
    /* Header styling */
    .main-header {
        background: linear-gradient(135deg, #1971c2 0%, #1864ab 100%);
        padding: 2rem;
        border-radius: 10px;
        margin-bottom: 2rem;
        box-shadow: 0 4px 6px rgba(18, 7, 165, 0.1);
        display: flex;
        justify-content: space-between;
        align-items: center;
    }
    
    .header-text {
        flex: 1;
    }
    
    .header-logo {
        flex-shrink: 0;
        margin-left: 2rem;
    }
    
    .header-logo img {
        height: 60px;
        width: auto;
    }
    
    .main-header h1 {
        color: white;
        margin: 0;
        font-size: 2.5rem;
        font-weight: 700;
    }
    
    .main-header p {
        color: rgba(255, 255, 255, 0.9);
        margin: 0.5rem 0 0 0;
        font-size: 1.1rem;
    }
    
    /* Footer styling */
    .footer {
        text-align: center;
        color: #666;
        padding: 1.5rem 1rem;
        margin-top: 3rem;
        border-top: 1px solid #e0e0e0;
        background: #f8f9fa;
    }
    
    .footer p {
        margin: 0;
    }
    </style>
    """, unsafe_allow_html=True)

# Header with Gildan branding and logo
logo_path = Path(__file__).parent.parent / "assets" / "g_logo_w3c_clean.svg"
logo_html = ""

try:
    if logo_path.exists():
        svg_base64 = get_base64_svg(logo_path)
        logo_html = f'<img src="data:image/svg+xml;base64,{svg_base64}" alt="Gildan">'
except Exception as e:
    pass

st.markdown(f"""
    <div class="main-header">
        <div class="header-text">
            <h1>AP Invoice Agent</h1>
            <p>Streamline your Accounts Payable processes with intelligent automation</p>
        </div>
        <div class="header-logo">
            {logo_html}
        </div>
    </div>
    """, unsafe_allow_html=True)

st.markdown("## Key Features")

# Define page references for navigation
email_agent = st.Page("pages/email_agent.py", title="Email Agent")
code_search = st.Page("pages/code_based_search.py", title="Code Based Search")
supplier_search = st.Page("pages/supplier_name_search.py", title="Supplier Name Search")

# Feature cards with navigation
col1, col2, col3 = st.columns(3)

with col1:
    if st.button("📧 Email Agent", key="email_btn", use_container_width=True):
        st.switch_page(email_agent)
    st.markdown("""
        <div style="background: #f0f4ff; padding: 1rem; border-radius: 8px; border-left: 4px solid #1207a5; margin-top: -1rem;">
            <p style="color: #2c3e50; margin: 0;">AI-powered email parsing automatically extracts invoice data from emails. Reduces manual entry and accelerates processing time.</p>
        </div>
        """, unsafe_allow_html=True)

with col2:
    if st.button("🔍 Code Based Search", key="code_btn", use_container_width=True):
        st.switch_page(code_search)
    st.markdown("""
        <div style="background: #f0f4ff; padding: 1rem; border-radius: 8px; border-left: 4px solid #1207a5; margin-top: -1rem;">
            <p style="color: #2c3e50; margin: 0;">Quickly locate invoices using purchase order codes, invoice numbers, or internal reference codes. Fast and accurate retrieval of financial documents.</p>
        </div>
        """, unsafe_allow_html=True)

with col3:
    if st.button("🏭 Supplier Name Search", key="supplier_btn", use_container_width=True):
        st.switch_page(supplier_search)
    st.markdown("""
        <div style="background: #f0f4ff; padding: 1rem; border-radius: 8px; border-left: 4px solid #1207a5; margin-top: -1rem;">
            <p style="color: #2c3e50; margin: 0;">Search invoices by supplier or vendor name. View complete transaction history and simplify supplier relationship management.</p>
        </div>
        """, unsafe_allow_html=True)

# Footer at the very end
st.markdown("""
    <div class="footer">
        <p>Powered by Streamlit & Snowflake | <span style='color: #1207a5; font-weight: 600;'>Gildan</span> © 2025</p>
    </div>
    """, unsafe_allow_html=True)