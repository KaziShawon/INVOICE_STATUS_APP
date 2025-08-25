import os
import sys
import time
import uuid
import json
from pathlib import Path
from typing import List, Optional

import tiktoken
from pydantic import BaseModel, Field
from opentelemetry import trace, metrics

from llama_index.core.program import FunctionCallingProgram

from .Prompt import InvoiceExtractionPrompt

# Define the pydantic data model for extracted entities
class EmailData(BaseModel):
    """
    Data model for email extracted information, including invoice number,
    purchase order number, and supplier code.
    """

    invoice_number: Optional[List[Optional[str]]] = Field(None, description="Invoice number")
    po_number: Optional[List[Optional[str]]] = Field(None, description="Purchase Order number")
    supplier_code: Optional[List[Optional[str]]] = Field(None, description="Supplier code")

    # detected language and parser flag
    language: Optional[str] = Field(None, description="Detected language: 'english', 'spanish', or 'unknown'")
    is_english: Optional[bool] = Field(False, description="True if the language is english, False otherwise")

class ParserAgent:
    """
    Encapsulates an invoice extraction agent using Azure OpenAI and llama_index
    """

    def __init__(self, llm=None):
        # ── Acquire tracer & meter ────────────────────────────────────────────
        self._tracer = trace.get_tracer(__name__)
        self._meter  = metrics.get_meter(__name__)

        # ── Define metrics instruments ────────────────────────────────────────
        self._response_time_ms = self._meter.create_histogram(
            name="parser_agent.response_time_ms",
            description="LLM response time in ms"
        )
        self._input_tokens = self._meter.create_counter(
            name="parser_agent.input_tokens",
            description="Number of tokens sent to LLM"
        )
        self._output_tokens = self._meter.create_counter(
            name="parser_agent.output_tokens",
            description="Number of tokens received from LLM"
        )

        # ── Tiktoken encoder for gpt-4o-mini ────────────────────────────────
        self._encoder = tiktoken.get_encoding("o200k_base")

        prompt_obj = InvoiceExtractionPrompt()
        self.parser_prompt_tmpl = prompt_obj.get_template()

        # Configure AzureOpenAI LLM if not provided
        self.llm = llm
        # Prepare function-calling program
        self.program = FunctionCallingProgram.from_defaults(
            output_cls=EmailData,
            llm=self.llm,
            prompt=self.parser_prompt_tmpl,
            # verbose=True,
        )

    def parse_email(self, email_body: str) -> dict:
        """
        Parses an email message body to extract invoice/PO/supplier code.
        Returns a dict representation of the structured data.
        """
        # Generate log_id within VARCHAR(128)
        ts = time.time_ns() // 1_000_000
        u8 = uuid.uuid4().hex[:8]
        raw = f"{ts}_{u8}"
        log_id = raw if len(raw) <= 128 else raw[-128:]

        start = time.time()
        # Count input tokens
        input_tokens = len(self._encoder.encode(email_body))

        # Trace & record LLM call
        with self._tracer.start_as_current_span("ParserAgent.parse_email") as span:
            span.set_attribute("email_length", len(email_body))
            span.set_attribute("llm_input_tokens", input_tokens)

            output = self.program(email_msg_content=email_body)
            out_json = json.dumps(output.model_dump())
            output_tokens = len(self._encoder.encode(out_json))

            elapsed_ms = (time.time() - start) * 1000

            self._response_time_ms.record(elapsed_ms)
            self._input_tokens.add(input_tokens)
            self._output_tokens.add(output_tokens)

            span.set_attribute("llm_elapsed_ms", elapsed_ms)
            span.set_attribute("llm_output_tokens", output_tokens)

        timings={"elapsed_ms": elapsed_ms},
        tokens={"input": input_tokens, "output": output_tokens}

        return output.model_dump(), log_id, timings, tokens