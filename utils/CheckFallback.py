import os
import pandas as pd
from typing import List

class GetFallbackNums:
    '''
    Identify if there are any remaining PO numbers between the requested PO numbers from email and Identified
    PO numbers from F0411 that are not processed. If found, then the PO numbers should be searched in F4311.
    '''
    def __init__(self, df: pd.DataFrame, invoices: List[str] | None, ponumbers: List[str] | None):
        self.df = df
        self.invoices = invoices
        self.ponumbers = ponumbers
        self.invs_remains: set[str] = set()
        self.pons_remains: set[str] = set()

    def get_po_numbers(self) -> List[str]:
        required = {"Invoice Number", "PO Number"}
        missing = required - set(self.df.columns)
        if missing:
            raise KeyError(f"Missing required column(s): {', '.join(sorted(missing))}")

        invs = self.df['Invoice Number'].tolist()
        pons = self.df['PO Number'].tolist()

        self.invs_remains = self.remains(invs, self.invoices)
        self.pons_remains = self.remains(pons, self.ponumbers)
        
        return list(self.pons_remains)
    
    def is_fallback(self) -> bool:
        if not self.pons_remains:
            po_remains = self.get_po_numbers()
            return len(po_remains) > 0

        return len(self.pons_remains) > 0
    
    def remains(self, identifiedVals: list[str] | None, RequestedVals: list[str] | None) -> set[str]:
        """
        Calculate remaining values that were requested but not identified.
        Returns empty set if RequestedVals is None/empty (nothing to compare).
        """
        if not RequestedVals:
            return set()
        
        identified_set = set(identifiedVals or [])
        return set(RequestedVals) - identified_set