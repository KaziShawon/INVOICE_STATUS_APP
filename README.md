# Table of Contents
- [Overview :bell:](#overview)
- [Project Structure](#project-structure)
- [Installation](#installation)
- [Usage](#usage)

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