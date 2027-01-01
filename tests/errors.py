"""Errors raised by the verification scripts."""

from __future__ import annotations


class VerificationError(Exception):
    """Base class for verification failures."""


class FetchError(VerificationError):
    """The market-data service did not return the bars asked for."""


class CliError(VerificationError):
    """The blood-wicks binary refused a request or did not run."""
