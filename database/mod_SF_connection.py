'''
The aim of this module is to set up the connections to SF and SQL servers (and the credentials when running locally)
'''
import os
import sys
import json
import time
import base64
import requests
import snowflake
import pandas as pd
from snowflake.snowpark import Session
from snowflake.connector import SnowflakeConnection
from snowflake.connector.pandas_tools import write_pandas

from utils import GetCredentials

class SF_Connection:
    """
    A class for establishing and managing a connection to Snowflake.

    Attributes:
        database (str): The Snowflake database name.
        schema (str): The Snowflake schema to use.
        warehouse (str): The Snowflake warehouse to use.
        role (str): The Snowflake role to assume.
        running (str): Mode of running ('locally' or server; default is server).
    """
    def __init__(self, database: str, schema: str, warehouse: str, role: str) -> None:
            self.database: str = database
            self.schema: str = schema
            self.wh: str = warehouse
            self.role: str = role
            self.connection: SnowflakeConnection = self._create_connection()

    def _create_connection(self) -> SnowflakeConnection:
        """Creates a Snowflake connection based on the environment.
        Returns:
            SnowflakeConnection: A Snowflake connection object.
        """
        creds = GetCredentials(kvname=os.getenv('key_vault_name'))
        account: str = "gildan.east-us-2.azure"
        okta_oauth_token_endpoint: str = os.getenv("OKTA_OAUTH_TOKEN_ENDPOINT", "") + "/" + os.getenv("SERIAL_NUMBER") + "/v1/token"
        scope: str = os.getenv("SCOPE", "")
        client_id, client_secret = creds.get_db_credentials()
        if not scope or not client_secret or not client_id or not okta_oauth_token_endpoint:
            raise ValueError("Environment variables are missing.")
        client_credentials: str = f"{client_id}:{client_secret}"
        encoded_credentials: str = base64.b64encode(client_credentials.encode("utf-8")).decode("utf-8")
        headers: dict[str, str] = {
            "Accept": "application/json",
            "Authorization": f"Basic {encoded_credentials}",
            "Cache-Control": "no-cache",
            "Content-Type": "application/x-www-form-urlencoded",
        }
        data: dict[str, str] = {"grant_type": "client_credentials", "scope": scope}
        response: requests.Response = requests.post(okta_oauth_token_endpoint, headers=headers, data=data, timeout=10)
        if not response.ok:
            raise ConnectionError("Failed to obtain access token.")
        access_token: str = response.json().get("access_token", "")
        try:
            print("Attempting to connect using OAuth authentication...")
            print(f"Role: {self.role}")
            print(f"Warehouse: {self.wh}")
            connection2: SnowflakeConnection = snowflake.connector.connect(
                account=account,
                database=self.database,
                role=self.role,
                schema=self.schema,
                token=access_token,
                warehouse=self.wh,
                authenticator="oauth",
            )
            print("Connection successful!")
            return connection2
        except Exception as e:
            raise Exception(f"Error while connecting: {e}")

    def execute_query(self, query, params):
        """
        Executes a SQL query on the Snowflake database.

        Args:
            query (str): The SQL query to execute.

        Returns:
            list: Results of the executed query.
        """
        with self.connection.cursor() as cursor:
            cursor.execute(query, params)
            result = cursor.fetchall()
        return result

    def import_df_from_SF_query(self, query, params=None):
        """
        Imports data into a Pandas DataFrame using a SQL query with optional parameters.

        Args:
            query (str): The SQL query to fetch data.
            params (tuple or dict, optional): The parameters to pass to the query (default is None).

        Returns:
            pd.DataFrame: DataFrame containing the query results.
        """
        if params:
            df = pd.read_sql(query, self.connection, params=params)
        else:
            df = pd.read_sql(query, self.connection)

        # print(f"Successfully imported {len(df)} rows.")
        return df

    def import_df_from_SF(self, table):
        """
        Fetches all data from a Snowflake table into a Pandas DataFrame.

        Args:
            table (str): Name of the Snowflake table.

        Returns:
            pd.DataFrame: DataFrame containing the table data.
        """
        query = f"SELECT * FROM {table}"
        return pd.read_sql(query, self.connection)
    
    def import_short_df_from_SF(self, table):
        """
        Fetches all data from a Snowflake table into a Pandas DataFrame.

        Args:
            table (str): Name of the Snowflake table.

        Returns:
            pd.DataFrame: DataFrame containing the table data.
        """
        query = f"SELECT * FROM {table} LIMIT 5"
        return pd.read_sql(query, self.connection)
    
    def check_table_availability(self, table):
        """
        Checks if the specified table exists in the given database and schema in Snowflake.
        
        Args:
            table (str): The name of the table to check for existence.

        Returns:
            bool: True if the table exists, False otherwise.
            
        Steps:
            - Executes a SQL query against Snowflake's INFORMATION_SCHEMA.TABLES to check the table count.
            - If the count is greater than 0, the table exists.
            - Prints a message if the table exists and returns a boolean indicating existence.
        """
        
        query = f"""
                    SELECT COUNT(*) 
                    FROM {self.database}.INFORMATION_SCHEMA.TABLES 
                    WHERE TABLE_NAME = '{table}' 
                    AND TABLE_SCHEMA = '{self.schema}'
                """
        
        with self.connection.cursor() as cursor:
            cursor.execute(query)
            result = cursor.fetchall()
        
        if result[0][0] > 0:
            exists_status = True
        else:
            exists_status = False

        if exists_status:
            print(f"Table: {table} exists")

        return exists_status
    
    def export_df_to_SF(self, df, table_name, overwrite=True):
        """
        Exports a Pandas DataFrame to a Snowflake table.

        Args:
            df (pd.DataFrame): The DataFrame to export.
            table_name (str): The Snowflake table name.
            overwrite (bool): Whether to overwrite the table (default: True).

        Returns:
            None
        """
        success, nchunks, nrows, _ = write_pandas(self.connection, df, table_name, overwrite=overwrite)
        if success:
            print(f"Successfully inserted {nrows} rows into {table_name}.")
        else:
            print(f"Unsuccessful while insertion {nrows} rows into {table_name}.")

    def log_to_SF(self, log_id, email_body, response, parsed, timings, tokens):
            insert_sql = """
                INSERT INTO DATA_SCIENCE_DEV.AI_CHATBOT.AP_INVOICE_LLM_LOGS
                    (LOG_ID, TIMESTAMP_UTC, INPUT, RESPONSE, OUTPUT, METRICS, TOKENS)
                SELECT
                    %s,
                    %s,
                    %s,
                    %s,
                    PARSE_JSON(%s),
                    PARSE_JSON(%s),
                    PARSE_JSON(%s)
            """
            # Build an ISO‐8601 UTC timestamp
            ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            # Serialize your dicts to JSON strings
            output_json  = json.dumps(parsed)
            metrics_json = json.dumps(timings)
            tokens_json  = json.dumps(tokens)

            with self.connection.cursor() as cur:
                cur.execute(
                    insert_sql,
                    (
                        log_id,
                        ts,
                        email_body,
                        response,
                        output_json,
                        metrics_json,
                        tokens_json,
                    )
                )

    def close_connection(self):
        """
        Closes the Snowflake connection.

        Returns:
            None
        """
        if self.connection:
            self.connection.close()
            print("Snowflake connection closed.")


class Snowpark_Session:
    """
    A class for establishing and managing a connection to Snowflake.

    Attributes:
        database (str): The Snowflake database name.
        schema (str): The Snowflake schema to use.
        warehouse (str): The Snowflake warehouse to use.
        role (str): The Snowflake role to assume.
    """

    def __init__(self, database, schema, warehouse, role):
        self.database = database
        self.schema = schema
        self.wh = warehouse
        self.role = role
        self.session = self._create_session()
        if not self.session:
            raise ConnectionError("Failed to establish a Snowpark session.")

    def _create_session(self):
        """
        Creates a Snowflake connection based on the environment.

        Returns:
            connection (object): A Snowflake connection object.
        """
        account = 'gildan.east-us-2.azure'

        try:
            if sys.platform in ['win32', 'darwin']:  # Windows or macOS
                user = os.getlogin()
                print(f"Logged-in user: {user}")
                print("Attempting to connect using ExternalBrowser authentication...")
                session = Session.builder.configs({
                    "user": user + '@gildan.com',
                    "account": account,
                    "database" : self.database,
                    "schema": self.schema,
                    "warehouse": self.wh,
                    "role": self.role,
                    "authenticator": 'externalbrowser'}
                ).create()
                print("Snowpark session successfully established!")
                return session

            elif sys.platform == 'linux':
                user = os.getenv('SF_USERNAME')
                password = os.getenv('SF_PASSWORD')

                if not user or not password:
                    raise ValueError("Environment variables SF_USERNAME and SF_PASSWORD must be set on Linux.")

                print("Attempting to connect using Username/Password authentication...")
                session = Session.builder.configs({
                    "user": user,
                    "account": account,
                    "password":password,
                    "database" : self.database,
                    "schema": self.schema,
                    "warehouse": self.wh,
                    "role": self.role}
                ).create()
                print("Snowpark session successfully established!")
                return session

            else:
                raise EnvironmentError("Unsupported platform for Snowflake connection.")

        except Exception as e:
            print(f"Error while connecting: {e}")
            raise  # Re-raise the exception to make debugging easier

    def close_session(self):
        """
        Closes the Snowflake connection.

        Returns:
            None
        """
        if self.session:
            self.session.close()
            print("Snowpark session closed!")

    def __getattr__(self, name):
        """
        Delegate attribute access to the underlying Snowpark session.
        """
        return getattr(self.session, name)