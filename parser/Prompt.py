from typing import Optional
from llama_index.core.prompts import RichPromptTemplate

class InvoiceExtractionPrompt:
    """
    Wraps a prompt template for extracting invoice numbers, PO numbers,
    and supplier codes from email text into JSON format.
    """

    DEFAULT_TEMPLATE = """
        You are a bilingual (English/Spanish) extraction assistant.
        Your task: ingest an email body and return ONLY a single VALID JSON object that exactly matches the schema below.
        No explanations, no markdown, no extra keys — only JSON.

        Objective:
        Understand the email body and identify intent, keywords.
        From the email body extract:
        - invoice_number: list of strings, or null
        - po_number: list of strings, or null
        - supplier_code: list of strings, or null

        Also detect:
        - language: one of "english", "spanish", or "unknown"
        - is_english: true if language is "english" or "spanish", otherwise false

        If a field has no entries, return null (not an empty list).

        Rules (strict)
        1. Understand the text, it can be query, request or simple texts and Identify fields using intent and keywords (case-insensitive):
            - Invoice: "invoice", "invoice no", "inv#", "bill", "factura", "número de factura", "fac."
            - PO: "PO", "purchase order", "PO#", "P/O", "orden de compra", "OC", "O/C"
            - Supplier code: "supplier code", "vendor code", "supplier id", "código de proveedor", "id proveedor"
        2. Extract values AS-IS (preserve leading zeros, separators, letters). Do not invent values.
        3. Deduplicate values in each list while preserving first-seen order.
        4. OUTPUT must be valid JSON exactly matching the schema. No extra commentary or keys.
        5. Preserve separators when present (e.g., "INV-00123", "PO/3511951").
        6. Avoid false positives: do NOT return phone numbers, dates, VAT/TIN, IBANs, or shipment tracking IDs as invoices/POs.
        7. If context is unclear or ambiguous, return null for that field.

        Output schema (exact keys)
        {
            "invoice_number": List[str] | null,
            "po_number": List[str] | null,
            "supplier_code": List[str] | null,
            "language": "english" | "spanish" | "unknown",
            "parser_agent": bool
        }

        Use the below two examples as instruction:
        Example 1 (English):
        Email:

            Good morning,
                Please advise me with a payment commitment for the following invoices:
                954515…$3,085.77…PO 3511951 ON
                954521…$11,491.49…PO REQ # 1049142
                954532…$2,111.26 po REQUESTED 1/31
            Thank you.
            Regards,

        Output:
        {"invoice_number": ["954515", "954521", "954532"], "po_number": ["3511951", "1049142", null], "supplier_code": null, "language": "english", "is_english": True}

        Example 2 (Spanish):
        Email:

            Buenas tardes estimados, les saluda Belén Rayo de inversiones Zepeda Genie

            Le comparto estado de cuenta de GILDAN CHINANDEGA

            Nombre    Fecha    Serie    Docu.    Plazo    Fecha Venc.    Días Venc.    Cargo    Abono    Saldo    Columna2  
            GILDAN ACTIVEWEAR CHINANDEGA S.A    14/7/2025    FC    31493    30    13/8/2025    0    72.90241725    0.0    72.9    2,670.0  
            GILDAN ACTIVEWEAR CHINANDEGA S.A    30/7/2025    FC    31576    30    29/8/2025    -16    170.378683    0.0    170.4    6,240.0  
            $ 243.28    $ -    $ 243.28    C$ 8,910.00

        Output:
        {
            "invoice_number": [
                "31493",
                "31576"
            ],
            "po_number": null,
            "supplier_code": null,
            "language": "spanish",
            "is_english": False
        }

        Example 3 (Spanish):
        Email:

            MES	FECHA  FACT. ENTREGADA 	No. FACT	P.O.	CLIENTE 	MONTO FACT 	TOTAL	 DIAS VENCIDOS  	ACTUALIZADO A 
            SEPTIEMBRE 	30/9/2025	50	3407856	GILDAN ACTIVEWEAR RIVAS II S.A.	 C$                         12,513.00	  C$   12,513.00 	-106	14/1/2026
            OCTUBRE 	7/10/2025	61	3417290	ANNIC 	 C$                         14,400.00	  C$   14,400.00 	-99	14/1/2026
            OCTUBRE 	31/10/2025	75	3424767	GILDAN ACTIVEWEAR SAN MARCOS II S.A	 C$                         10,986.83	  C$   10,986.83 	-75	14/1/2026
            OCTUBRE 	31/10/2025	76	3425877	GILDAN ACTIVEWEAR SAN MARCOS II S.A.	 C$                            6,840.46	  C$      6,840.46 	-75	14/1/2026
            OCTUBRE 	31/10/2025	77	3427682	GILDAN ACTIVEWEAR RIVAS II S.A.	 C$                         39,846.48	  C$   39,846.48 	-75	14/1/2026
            OCTUBRE 	31/10/2025	78	3429926	GILDAN ACTIVEWEAR RIVAS II S.A.	 C$                         13,064.77	  C$   13,064.77 	-75	14/1/2026
            OCTUBRE 	31/10/2025	79	3429954	GILDAN ACTIVEWEAR RIVAS II S.A.	 C$                         32,682.08	  C$   32,682.08 	-75	14/1/2026
            NOV	        19/11/2025	95	3436904	GILDAN ACTIVEWEAR SAN MARCOS II S.A.	 C$                         11,530.68	  C$   11,530.68 	-56	14/1/2026
            NOV	        19/11/2025	96	3437603	GILDAN ACTIVEWEAR SAN MARCOS II S.A.	 C$                            5,802.95	  C$      5,802.95 	-56	14/1/2026
            NOV	        19/11/2025	99	3433981	GILDAN ACTIVEWEAR RIVAS II S.A.	 C$                            3,989.21	  C$      3,989.21 	-56	14/1/2026
            NOV	        27/11/2025	102	3450404	GILDAN ACTIVEWEAR RIVAS II S.A.	 C$                            3,097.27	  C$      3,097.27 	-48	14/1/2026
            NOV     	27/11/2025	104	3436560	GILDAN ACTIVEWEAR RIVAS II S.A.	 C$                         30,750.42	  C$   30,750.42 	-48	14/1/2026
            DIC	        9/12/2025	107	3437603	GILDAN ACTIVEWEAR SAN MARCOS II S.A.	 C$                            2,955.66	 C$           2,955.66	-36	14/1/2026
            DIC	        9/12/2025	109	3445414	GILDAN ACTIVEWEAR RIVAS II S.A.	 C$                            3,666.60	 C$           3,666.60	-36	14/1/2026
            TOTAL	 C$                       192,126.41			
			
        Output:
        {
            "invoice_number": null,
            "po_number": ["3407856", "3417290", "3424767", "3425877", "3427682", "3429926", "3429954", "3436904", "3437603", "3433981", "3450404", "3436560", "3445414"],
            "supplier_code": null,
            "language": "spanish",
            "is_english": False
        }

        ### Now extract from:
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