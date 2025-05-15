# Table of Contents
- [Overview :bell:](#overview)
- [Project Structure](#project-structure)
- [Installation](#installation)
- [Usage](#usage)

# Overview

This Streamlit app allows users to:

- Query invoice status and amounts from Snowflake, summarizing open and gross amounts per invoice.
- Fetch supplier invoice histories with optional PO filtering.
- Fall back to PO status lookups if invoice records are missing.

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