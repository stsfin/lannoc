"""The signature of a person: their own text below the e-mails that they send to customers from a ticket.

Everybody writes it under My account (z9-ticket-signature.js). It is saved with their picture in profiles.json. The ticket keeps the
answer without it, and e-mails that Z9 sends by itself have none."""
from __future__ import annotations

from pathlib import Path

from z9_my_account import own_profile


def signed(data_dir: Path | str, person: str, text: str) -> str:
    """The text with the signature of this person below it. "-- " is the line by which mail programs know a signature."""
    own = own_profile(data_dir, person).get("signature")
    return f"{text}\n\n-- \n{own}" if own else text
