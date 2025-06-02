import os
import sys
from azure.core.exceptions import AzureError
from azure.keyvault.secrets import SecretClient
from azure.identity import DefaultAzureCredential

if sys.platform == 'win32' or sys.platform == 'darwin':
    from dotenv import load_dotenv
    load_dotenv(r"C:\Users\ksshawon\Work-Repo\Account_Payable_Automation\.env")
    
class GetCredentials:
    def __init__(self, kvname: str):
        KVUri = f"https://{kvname}.vault.azure.net"
        self.client = SecretClient(vault_url=KVUri, credential=DefaultAzureCredential())

    def _get_secret(self, secret_name):
        try:
            secret = self.client.get_secret(secret_name)
            return secret.value
        except AzureError as e:
            # Handle specific exceptions as needed
            raise RuntimeError(f"Failed to retrieve secret '{secret_name}'.") from e

    def get_openai_api_key(self):
        return self._get_secret("AP-AZURE-OPENAI-API-KEY")
    
    def get_db_credentials(self):
        rs_sfcl = self._get_secret("SF-CLIENT-ID")
        rs_sfcs = self._get_secret("SF-CLIENT-SECRET")

        return rs_sfcl, rs_sfcs