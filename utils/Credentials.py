import os
import sys
from pathlib import Path
from azure.core.exceptions import AzureError
from azure.keyvault.secrets import SecretClient
from azure.identity import DefaultAzureCredential

# 1) Find project root (two levels up if running from app_pages/)
root = Path(__file__).resolve().parent.parent
# 2) Ensure it’s first on sys.path
sys.path.insert(0, str(root))

if sys.platform == 'win32' or sys.platform == 'darwin':
    from dotenv import load_dotenv
    load_dotenv(os.path.join(str(root), '.env'))
    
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
        return self._get_secret("AP-AZURE-OPENAI-API-KEY-NEW")
    
    def get_db_credentials(self):
        rs_sfcl = self._get_secret("SF-CLIENT-ID")
        rs_sfcs = self._get_secret("SF-CLIENT-SECRET")

        return rs_sfcl, rs_sfcs