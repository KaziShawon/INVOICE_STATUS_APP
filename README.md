# Table of Contents
- [Overview :bell:](#overview)
- [Project Structure](#project-structure)
- [Installation](#installation)
- [Usage](#usage)
- [Technical Documentation](#Technical_Documentation)

# Overview

This Streamlit app allows users to:

- Query invoice status and amounts from Snowflake, summarizing open and gross amounts per invoice.
- Fetch supplier invoice histories with optional Purchase Order filtering.
- Fall back to Purchase Order status lookups if invoice records are missing.

It uses a modular design with dedicated handler classes, a query builder for dynamic SQL, and a connection layer supporting both Snowflake Connector and Snowpark sessions. This structure promotes separation of concerns and ease of maintenance.

# Project Structure

```
├── .github/
│   └── workflows/
│       └── main_ap-invoice-agent.yml   # GitHub Actions workflow for CI/CD pipeline
├── .streamlit/
│   └── secrets.toml                    # Streamlit configuration file for storing secrets
├── data/                               # Directory for storing raw and processed data files
├── database/
│   ├── __init__.py                     # Initializes the database module
│   ├── mod_SF_connection.py            # Module handling Snowflake database connections
│   ├── QueryBuilder.py                 # Utility for building and managing database queries
│   └── sf_credentials.py               # Stores Snowflake credentials securely
├── handlers/
│   ├── __init__.py                     # Initializes the handlers module
│   ├── SupplierHandler.py              # Manages supplier-related functionalities
│   └── InvoiceHandler.py               # Handles invoice-related operations and logic
├── notebooks/
│   ├── .env                            # Environment variables for jupyter notebook configurations
│   └── experiments.ipynb               # Jupyter notebook for experimental analyses
├── utils/
│   └── Logger.py                       # Custom logging utility for the application
├── .gitignore                          # Specifies files and directories to be ignored by Git
├── invoice_app.py                      # Main entry point for the Streamlit application
├── poetry.lock                         # Locks the versions of dependencies for reproducibility
├── pyproject.toml                      # Defines project metadata and dependencies for Poetry
├── README.md                           # Project documentation and overview
└── requirements.txt                    # Lists Python package dependencies
```

# Installation

### Prerequisites
- **Python 3.11.9**: Ensure you have a compatible version of Python installed.
- **Poetry**: Used for dependency management. Follow [Poetry’s installation guide](https://python-poetry.org/docs/#installation).
- **Anaoconda**: Anaconda Environment setup with Snowflake.
- **Snowflake Account**: Collect Required for connecting to the data warehouse.

### Setup Steps
1. **Clone the Repository**
   ```bash
   git clone <repository_url>
   cd <repository_directory>
2. **Setup Poetry**
    ```bash
    poetry init
    poetry install
3. **Configure Environment Variables**
    - Create secrets.toml file inside .streamlit directory.
    - Store database credentials in the secrets.toml file.
        - database: Name of the database
        - schema: Name of the schema
        - warehouse: Name of the warehouse
        - role: Name of the role
    - Create a .env file inside notebooks directory and set the above environment variables.

# Usage
Run the `invoice_app.py` script to start the streamlit application locally.

```bash
poetry run streamlit run invoice_app.py
```

When executed the application will be prompted to choose two options:
1. **Code Based Search**: This will allow the user search the status of invoice based on invoice number, purchase order number and supplier code. These options are available as a input field. Code based search is divided into two options:
    - Single Invoice Status: This option allow the user to provide input for single invoice number.
    - Multi Invoice Status: This option allow the user to provide input for multiple invoice numbers with comma seperated input.
2. **Supplier Name Based Search**: This option allows the user to search the status based on the gildan's supplier name.

After filling up the input fields the user needs to click the `Check Invoice Status` button which will show the results as a table.

# Technical Documentation

## System Architecture

![APInvoiceArc](./assets/AP_20Invoice_20Architecture.png)

The AP Invoice Agent is implemented as a cloud‑native web application hosted in Azure App Service. Its end‑to‑end deployment, security, and monitoring are organized as follows:

1. Continuous Integration & Deployment:
    - Source is maintained in a Git repository.
    - A GitHub Actions workflow automatically builds and deploys the AP Invoice App to Azure app service whenever new commits are pushed.
2. Web Application Hosting & Networking
    - The AP Invoice Agent Streamlit App runs on Azure App Service.
    - A custom DNS name is managed via Azure App Service Domains, with authoritative records in Azure Cloud DNS.
    - Client browsers resolve the application’s public endpoint through Cloud DNS and App Service Domains, then connect securely to the App Service.
3. Authentication & Authorization
    - All user access is protected by Azure Active Directory and the access restricted to a certain group.
    - Incoming requests to the App Service are redirected to Azure AD for authentication (OAuth/OIDC), then returned as secure, bearer‑token‑protected calls to the application. Once verified, the application will be visible to the user.
4. Data Integration
    - The AP Invoice App interacts with an enterprise Snowflake data warehouse for invoice storage, lookup, and reporting.
5. Secrets Management & Monitoring
    - Any application secrets, connection strings, or certificates are stored in Azure Key Vault and retrieved at runtime using a managed identity.
    - Application health, performance metrics, and request traces are collected by Azure Application Insights to provide real‑time observability and diagnostics.

## Modules and Their Role

- `InvoiceHandler.py`: Encapsulates logic to fetch invoice data from Snowflake, aggregate open and gross amounts, and determine payment status (fully paid, partially paid, or in process). Falls back to PO status lookup when invoice records are missing.
- `SupplierHandler.py`: Retrieves and sorts invoice records for a given supplier (and optional PO), returning a DataFrame of recent invoices or an error message if none are found.
- `mod_SF_connection.py`: Defines two classes—`SF_Connection` for the Snowflake Connector and `Snowpark_Session` for the Snowpark API—handling authentication (browser or credentials), query execution, DataFrame import/export, and session management.
- `QueryBuilder.py`: Provides static methods to assemble parameterized SQL queries for:
    - Invoice lookups within a six‑month window (`invoice_f0411_query`),
    - PO status checks (`invoice_f4311_query`),
    - Supplier invoice histories across environments (`invoice_supplier_query`).
- `sf_credentials.py`: Loads Snowflake connection parameters (database, schema, warehouse, role) from environment variables or a `.env` file, exposing them via a simple getter method.
- `invoice_app.py`: Implements the Streamlit web application: initializes the Snowflake connection, renders the UI for invoice or supplier searches, invokes the appropriate handlers, and displays results in the browser.