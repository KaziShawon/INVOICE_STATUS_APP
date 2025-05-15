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
├── .github
|    ├── workflows                  # Main script to run file tracking and validation
|    ├── mod_SF_connection.py
├── modules
│   └── mod_SF_connection.py       # Module handling the Snowflake database connection and operations
├── .env                           # Environment variables for configuration (e.g., file paths, Snowflake credentials)
├── change_log
│   └── data_log.xlsx              # Log file tracking file modifications and metadata
|── Data
|   ├── FileDBTrack                # Directory containning reference Sheet to track the database, filename and table name
|   ├── Files                      # Directory containing the source Excel files
|   └── Template-Files             # Directory containing the template Excel files used for validation
├── poetry.lock                    # Poetry Lock file where library wheel information is stored.
├── poetry.toml                    # Poetry library verison file to reproduce the environment.
└── README.md                      # The code repository description
```