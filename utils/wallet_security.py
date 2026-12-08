"""Verification helpers for externally signed EVM wallet challenges."""

import re

from eth_account import Account
from eth_account.messages import encode_defunct
from eth_utils import to_checksum_address
from eth_utils.exceptions import ValidationError


ADDRESS_PATTERN = re.compile(r"^0x[0-9a-fA-F]{40}$")
SIGNATURE_PATTERN = re.compile(r"^0x[0-9a-fA-F]{130}$")


class WalletSignatureError(ValueError):
    """Raised when a signed wallet challenge does not prove address ownership."""


def verify_signed_challenge(challenge: str, address: str, signature: str) -> str:
    if not ADDRESS_PATTERN.fullmatch(address):
        raise WalletSignatureError("Enter a valid 20-byte EVM address.")
    if not SIGNATURE_PATTERN.fullmatch(signature):
        raise WalletSignatureError(
            "Signature must be a 65-byte `0x`-prefixed personal-sign signature."
        )
    try:
        normalized = to_checksum_address(address)
        recovered = Account.recover_message(
            encode_defunct(text=challenge), signature=signature
        )
    except (TypeError, ValueError, ValidationError) as error:
        raise WalletSignatureError("That signature or address is invalid.") from error
    if recovered.lower() != normalized.lower():
        raise WalletSignatureError("The signature does not prove ownership of that address.")
    return normalized
