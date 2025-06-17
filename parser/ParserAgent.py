import os
from typing import List, Optional
from pydantic import BaseModel, Field

from llama_index.llms.azure_openai import AzureOpenAI
from llama_index.core.program import FunctionCallingProgram

from Prompt import InvoiceExtractionPrompt

# Define the pydantic data model for extracted entities
class EmailData(BaseModel):
    """
    Data model for email extracted information, including invoice number,
    purchase order number, and supplier code.
    """

    invoice_number: Optional[List[Optional[str]]] = Field(None, description="Invoice number")
    po_number: Optional[List[Optional[str]]] = Field(None, description="Purchase Order number")
    supplier_code: Optional[List[Optional[str]]] = Field(None, description="Supplier code")

class ParserAgent:
    """
    Encapsulates an invoice extraction agent using Azure OpenAI and llama_index
    """

    def __init__(self, llm=None):
        prompt_obj = InvoiceExtractionPrompt()
        self.parser_prompt_tmpl = prompt_obj.get_template()

        # Configure AzureOpenAI LLM if not provided
        self.llm = llm
        # Prepare function-calling program
        self.program = FunctionCallingProgram.from_defaults(
            output_cls=EmailData,
            llm=self.llm,
            prompt=self.parser_prompt_tmpl,
            verbose=True,
        )

    def parse_email(self, email_body: str) -> dict:
        """
        Parses an email message body to extract invoice/PO/supplier code.
        Returns a dict representation of the structured data.
        """
        output = self.program(email_msg_content=email_body)
        return output.model_dump()