import streamlit as st
import base64
from pathlib import Path

# Function to convert image to base64 (SVG or PNG)
def get_base64_image(image_path):
    with open(image_path, "rb") as f:
        return base64.b64encode(f.read()).decode()

# Custom CSS for Gildan branding
st.markdown("""
    <style>
    /* Force light theme */
    [data-testid="stAppViewContainer"] {
        background-color: white;
    }
            
    /* Gildan Blue Theme */
    :root {
        --gildan-blue: #1864ab;
        --gildan-blue-light: #339af0;
        --gildan-blue-dark: #0a2844;
    }
    
    /* Remove default padding at bottom */
    .main .block-container {
        padding-bottom: 1rem;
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
        height: 150px;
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
    
    /* Feature Header */
    .feature-header {
        color: #135089;
    }
    
    /* Feature cards */
    .feature-card {
        background: #f0f4ff;
        padding: 1.5rem;
        border-radius: 8px;
        border-left: 4px solid #1864ab;
        box-shadow: 0 2px 4px rgba(0, 0, 0, 0.08);
        margin-bottom: 1rem;
        transition: transform 0.2s;
    }
    
    .feature-card:hover {
        transform: translateX(5px);
        box-shadow: 0 4px 8px rgba(18, 7, 165, 0.15);
        background: #e8f0ff;
    }
    
    .feature-card h3 {
        color: #1207a5;
        margin-top: 0;
        font-size: 1.3rem;
        cursor: pointer;
        text-decoration: none;
    }
    
    .feature-card h3 a {
        color: #1864ab;
        text-decoration: none;
    }
    
    .feature-card h3 a:hover {
        color: #17537a;
        text-decoration: none;
    }
    
    .feature-card p {
        color: #2c3e50;
        margin-bottom: 0;
    }
    
    /* Stats */
    .stat-box {
        background: white;
        padding: 1rem;
        border-radius: 6px;
        text-align: center;
        border: 2px solid #1207a5;
    }
    
    .stat-number {
        font-size: 2rem;
        font-weight: bold;
        color: #1207a5;
    }
    
    .stat-label {
        color: #666;
        font-size: 0.9rem;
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
logo_path = Path(__file__).parent.parent / "assets" / "gildan_logo_hires.png"
logo_html = ""

try:
    if logo_path.exists():
        if logo_path.suffix.lower() == '.svg':
            img_base64 = get_base64_image(logo_path)
            logo_html = f'<img src="data:image/svg+xml;base64,{img_base64}" alt="Gildan">'
        elif logo_path.suffix.lower() == '.png':
            img_base64 = get_base64_image(logo_path)
            logo_html = f'<img src="data:image/png;base64,{img_base64}" alt="Gildan">'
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

st.markdown(f"""
    <div class="feature-header">
        <h2>Key Features</h2>
    </div>
""", unsafe_allow_html=True)

# Get base URL from query params or default
base_url = st.query_params.get("base_url", "")
if not base_url:
    # Try to construct from context
    base_url = "/"

# Feature cards with links
st.markdown(f"""
    <div class="feature-card">
        <h3><a target="_self" href="{base_url}email_agent">Email Agent</a></h3>
        <p>AI-powered email parsing automatically extracts invoice query info from email body. Reduces manual entry and accelerates processing time.</p>
    </div>
    """, unsafe_allow_html=True)

st.markdown(f"""
    <div class="feature-card">
        <h3><a target="_self" href="{base_url}code_based_search">Invoice Search</a></h3>
        <p>Quickly locate invoices using purchase order codes, invoice numbers, or internal reference codes. Fast and accurate retrieval of account payables.</p>
    </div>
    """, unsafe_allow_html=True)

st.markdown(f"""
    <div class="feature-card">
        <h3><a target="_self" href="{base_url}supplier_name_search">Supplier Search</a></h3>
        <p>Search invoices by supplier name. View complete invoice status by searching partial or full name of supplier. Use PO Number to narrow down.</p>
    </div>
    """, unsafe_allow_html=True)

# Footer at the very end
st.markdown("""
    <div class="footer">
        <p>Powered by Data Science | <span style='color: #1207a5; font-weight: 600;'>Gildan</span> © 2025</p>
    </div>
    """, unsafe_allow_html=True)