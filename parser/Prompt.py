from typing import Optional
from llama_index.core.prompts import RichPromptTemplate

class InvoiceExtractionPrompt:
    """
    Wraps a prompt template for extracting invoice numbers, PO numbers,
    and supplier codes from email text into JSON format.
    """

    DEFAULT_TEMPLATE = """
        You are an expert assistant for extracting invoice numbers, PO numbers, and supplier codes from email body in JSON format.
        You extract data and returns it in JSON format, according to provided JSON schema, from given email body. The 
        invoice numbers, PO numbers, and supplier codes are not always available together.

        Here are some examples of how you should extract invoice numbers, PO numbers, and supplier codes from email in JSON format:
        <examples>
        Email: Good morning,
        Please advise me with a payment commitment for the following invoices:
        954515…$3,085.77…PO 3511951 ON
        954521…$11,491.49…PO REQ # 1049142
        954532…$2,111.26 po REQUESTED 1/31
        Thank you.
        Regards,

        Output: {"invoice_number": ["954515", "954521", "954532"], "po_number": ["3511951", "1049142", null], "supplier_code": null}
        </examples>

        Extract the invoice numbers, PO numbers, and supplier codes from below email body according to provided JSON schema:
        Email: {{ email_msg_content }}
        Output:
    """

    def __init__(self, template_str: Optional[str] = None):
        """
        Initialize the RichPromptTemplate using provided or default template.
        """
        self.tmpl = template_str or self.DEFAULT_TEMPLATE

    def get_template(self) -> RichPromptTemplate:
        """
        Returns a prompt with `email_msg_content` injected.
        Usage example:
            full_prompt = invoice_prompt.format("Buyer email text...")
        """
        return RichPromptTemplate(self.tmpl)