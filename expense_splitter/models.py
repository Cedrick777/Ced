from dataclasses import dataclass, field
from datetime import date


@dataclass
class Transaction:
    txn_date: date
    description: str
    amount: float
    source_file: str
    # Maps person name -> amount owed by that person for this transaction.
    # Populated during the interactive split step.
    split: dict = field(default_factory=dict)
    # Short label of the issuing bank ("BPI", "UB"), set by the parser.
    bank: str = ""
