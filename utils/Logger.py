import os
import sys
import logging
from pathlib import Path
from azure.monitor.opentelemetry import configure_azure_monitor

# 1) Find project root (two levels up if running from app_pages/)
root = Path(__file__).resolve().parent.parent
# 2) Ensure it’s first on sys.path
sys.path.insert(0, str(root))

if sys.platform == 'win32' or sys.platform == 'darwin':
    from dotenv import load_dotenv
    load_dotenv(os.path.join(str(root), '.env'))

class Logger:
    @staticmethod
    def log_error(error_msg):
        logging.error(error_msg)

    @staticmethod
    def log_info(info_msg):
        logging.info(info_msg)

class OTelConfigurator:
    _initialized = False

    @staticmethod
    def init(instance_id: str):
        """
        Initialize OpenTelemetry for the APInvoiceAgent service,
        tagging every span/metric with this specific instance_id.
        """
        # Only do this once per Python process
        if OTelConfigurator._initialized:
            return
        
        os.environ["OTEL_SERVICE_NAME"] = "APInvoiceAgent"
        os.environ["OTEL_RESOURCE_ATTRIBUTES"] = f"service.instance.id={instance_id}"
        configure_azure_monitor(
            connection_string=os.getenv("APPLICATIONINSIGHTS_CONNECTION_STRING"),
            enable_live_metrics=True,
            logger_name="APInvoiceAgentLog",
        )
        
        OTelConfigurator._initialized = True