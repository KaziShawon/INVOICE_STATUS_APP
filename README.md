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
├── pages/
|   ├── 1_Code_Based_Search.py          # Code Based Search Page
|   ├── 2_Supplier_Name_Search.py       # Supplier Nambe Based Search Page
│   └── 3_Email_Parser.py               # Email Parser Agent Page 
├── utils/
|   ├── __init__.py                     # Initializes the utils module
|   ├── Credentials.py                  # Azure Key-Vault Retrieval class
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

`or`

Clic this link: <a href="https://apinvoiceagent.gildan.com/" target="_blank">AP Invoice Agent</a> `You need to have access.`

When executed the application will be prompted to choose two options:
1. **Code Based Search**: This will allow the user search the status of invoice based on invoice number, purchase order number and supplier code. These options are available as a input field. Code based search is divided into two options:
    - Single Invoice Status: This option allow the user to provide input for single invoice number. Ex. `000-001-01-00006206`
    - Multi Invoice Status: This option allow the user to provide input for multiple invoice numbers with comma seperated input. Ex. `1025, 1025A, 1082, 1694`
2. **Supplier Name Based Search**: This option allows the user to search the status based on the gildan's supplier name. Ex. `gildan de sula` or `g.a.b`

The code or name can be used with partiality. For example, For this invoice number `000-001-01-00006206` we can also give input like `00006206`. It will get the all the invoices status that includes this partial number for the last six months as a table.

After filling up the input fields the user needs to click the `Check Invoice Status` button which will show the results as a table.

# Technical Documentation

## System Architecture

![APInvoiceArc](https://github.com/GildanActivewearInc/AP_Invoice_Agent/blob/main/assets/AP_Invoice_Architecture_v2.png)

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
- `SupplierHandler.py`: Retrieves and sorts invoice records for a given a supplier name (and optional PO), returning a DataFrame of recent invoices or an error message if none are found.
- `mod_SF_connection.py`: Defines two classes—`SF_Connection` for the Snowflake Connector and `Snowpark_Session` for the Snowpark API—handling authentication (browser or credentials), query execution, DataFrame import/export, and session management.
- `QueryBuilder.py`: Provides static methods to assemble parameterized SQL queries for:
    - Invoice lookups within a six‑month window (`invoice_f0411_query`),
    - PO status checks (`invoice_f4311_query`),
    - Supplier invoice histories across environments (`invoice_supplier_query`).
- `sf_credentials.py`: Loads Snowflake connection parameters (database, schema, warehouse, role) from environment variables or a `.env` file, exposing them via a getter method.
- `invoice_app.py`: Implements the Streamlit web application:=, initializes the Snowflake connection, renders the UI for invoice or supplier searches, invokes the appropriate handlers, and displays results in the browser.

### SQL Query Explanation

- `invoice_f0411_query`: This query retrieves all relevant invoice and payment information for purchase orders and suppliers matching the given patterns over the past six months, enriching each row with human‑readable names and statuses. It begins by selecting core invoice fields—company code, invoice number, supplier code, open and gross amounts, due date, PO number—and then:

    - **Supplier and Company Names**: Two LEFT JOINs to the address table (F0101) map the supplier code (RPAN8) and company code (RPCO) to their corresponding names (ABALPH), defaulting to “Unknown” if no match is found.
    - **Payment Date**: A derived table (PD) combines payment header (F0413) and payment detail (F0414) rows to produce each payment’s processing date (RMDMTJ), which is then LEFT JOINed back to the invoice on document number, type, and suffix.
    - **Invoice Status Mapping**: A CASE expression converts the raw status code (RPPST) into descriptive text—“Paid”, “Approved for payment”, “In payment process”, or “Unknown status”.
    - **Filtering Logic**: The WHERE clause applies three filters:
        - Purchase order (RPPO) and supplier code (RPAN8) must match the supplied wildcard patterns.
        - An optional {invoice_clause} can further restrict by invoice number(s).
        - Only invoices with due dates in the last six months (using DATEADD(MONTH, -6, CURRENT_DATE())) are returned.
    - **Ordering**: Finally, results are ordered by invoice number and descending due date to show the most recently due invoices first.

- `invoice_f4311_query`: This query extracts a filtered list of purchase‐order detail records and converts their internal status codes into human‐readable text. Specifically, it:

- Selects the company code (`PDCO`), PO type (`PDDCTO`) and PO number (`PDDOCO`) directly from the JDE F4311 table, which holds purchase‐order line details.
- Maps each combination of life‐cycle transition code (`PDLTTR`) and next‐transition code (`PDNXTR`) to a descriptive “Invoice Status” via a CASE expression, so that every numeric code pair becomes a clear status like “(Pending approval) – The order is open” or “(Order cancelled) – The order is closed”.
- Filters the results to only those POs whose number matches the given pattern (`WHERE PDDOCO LIKE %s`).
- Defaults to “Unknown Status” when a code pair isn’t explicitly listed.
- Maps each life‑cycle code pair to human‑readable text via CASE:
    - (Pending first approval) – The order is open
        - `PDLTTR = 220 AND PDNXTR = 240`
    - (Pending approval) – The order is open
        - `PDLTTR = 220 AND PDNXTR = 280`
        - `PDLTTR = 230 AND PDNXTR = 400`
    - (In approval route) – The order is open
        - `PDLTTR = 240 AND PDNXTR = 240`
    - (Fully approved) – The order is open
        - `PDLTTR = 240 AND PDNXTR = 280`
    - (Rejected Order)
        - `PDLTTR = 240 AND PDNXTR = 220`
    - (PO received) – The order has been received
        - `PDLTTR = 230 AND PDNXTR = 999`
    - (Order printed) – The order remains open
        - `PDLTTR = 280 AND PDNXTR = 400`
    - (PO approved) – The order remains open
        - PDLTTR = 280 AND PDNXTR = 380
    - (Order Received) – The order remains open
        - `PDLTTR = 280 AND PDNXTR = 999`
        - `PDLTTR = 380 AND PDNXTR = 999`
    - (Order printed OK type) – The order is open
        - `PDLTTR = 380 AND PDNXTR = 400`
    - (Partially received order) – The order remains open
        - `PDLTTR = 400 AND PDNXTR = 400`
    - (Order fully received) – The order is closed
        - `PDLTTR = 400 AND PDNXTR = 999`
    - (Reversed order) – The order remains open
        - any of
            - `PDLTTR = 999 AND PDNXTR IN (230,280,380,400,980)`
            - `PDLTTR = 999 AND PDNXTR = 400`
    - (Order cancelled) – The order is closed
            - `PDLTTR = 980 AND PDNXTR = 999`

## Cloud Architecture Overview:

The AP Invoice Agent is a Streamlit-based web application deployed on Azure App Service, leveraging a suite of integrated Azure services to ensure secure, reliable, and scalable operation.

### Web Application Hosting
- Platform: The application is built with Streamlit and hosted on Azure App Service, providing automated scaling, built‑in load balancing, and seamless CI/CD integration.
- Endpoint: It is publicly accessible via the custom URL: <a href="https://apinvoiceagent.gildan.com/" target="_blank">AP Invoice Agent</a>

### Identity and Access Management
- Azure Active Directory (AAD): Access is restricted to authorized Gildan employees. User identities are managed through AAD, which handles authentication and role-based access control (RBAC). Upon sign‑in, AAD validates the user’s corporate email address and issues tokens that the application uses to grant or deny access.

### Custom Domain and DNS
- Azure DNS: A private DNS zone is configured to map a branded domain (apinvoiceagent.gildan.com) to the Azure App Service endpoint. This enables a custom, user‑friendly URL instead of the default *.azurewebsites.net address. DNS records (A/AAAA and CNAME) are managed within Azure DNS for high availability and low-latency resolution.

### Secret Management
- Azure Key Vault: All sensitive data—such as database connection strings, API keys, and certificates—are stored in Key Vault. Managed identities for Azure resources grant the app secure, password‑less access to secrets, minimizing the risk of credential leakage.

### Monitoring and Diagnostics
- Application Insights: Integrated with the App Service, Application Insights provides real‑time telemetry on application performance, user behavior analytics, and automated anomaly detection. Error rates, response times, and custom traces are captured to facilitate rapid troubleshooting and continuous improvement.

## Continous Deployment

This GitHub Actions workflow automates packaging, testing, and deploying a Python-based invoice agent (`ap-invoice-agent`) to Azure App Service whenever code in the `main` branch is updated via a pull request or manually triggered. It is composed of two jobs—build and deploy—that run on Ubuntu runners, leverage secure permissions, manage artifacts across jobs, and use the official Azure Web Apps Deploy action to push a ZIP package built in the build job to the Production slot of the `ap-invoice-agent` App Service.

### Workflow Triggers

- Pull Request Closure on `main`: The workflow listens for `pull_request` events limited to the `closed` type on the `main` branch and only when Python code (`**.py`), YAML configs (`**.yml`), or the `requirements.txt` file change.
- Manual Dispatch A `workflow_dispatch` trigger allows ad‑hoc runs from the Actions tab without any code change.

#### Build Job
1. **Checkout Source**: Uses `actions/checkout@v4` to pull the repository into the runner workspace.
2. **Python Setup**: Installs Python 3.11 via `actions/setup-python@v5`, ensuring consistency across runners.
3. **Virtual Environment & Dependencies**: Creates an isolated `antenv` venv, activates it, and installs dependencies from `requirements.txt` using `pip install`
4. **Artifact Packaging**: Zips the entire workspace into a uniquely named file (`deployment-package-${GITHUB_RUN_ID}.zip`), excluding lock files, TOML, Git metadata, bytecode caches, and notebooks (`.ipynb`).
5. **Upload Artifact**: Persists the ZIP package for downstream jobs using `actions/upload-artifact@v4`, retaining it for 5 days.

#### Deploy Job
1. **Artifact Retrieval**: Downloads the packaged artifact from the build job via `actions/download-artifact@v4`.
2. **Unzip & Clean-Up**: Extracts the ZIP contents and removes any leftover `.zip` files to prepare the workspace for deployment.
3. **Azure Deployment**: Leverages `azure/webapps-deploy@v2` (the official Azure Web Apps Deploy action) to push the unpacked package to the `ap-invoice-agent` App Service under the Production slot, authenticated via a publish profile stored in GitHub Secrets (`AZUREAPPSERVICE_PUBLISHPROFILE`)