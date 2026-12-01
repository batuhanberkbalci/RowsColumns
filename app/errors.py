"""Shared exception for business-rule violations.

Query functions raise RuleViolation("human readable reason") when a cross-table rule fails
(wrong organization, overlap, missing certification, ...). Because the write runs inside
db.transaction(), raising it rolls the whole transaction back. Routes catch it and flash()
the message to the user (NFR-03: clear error messages).
"""


class RuleViolation(Exception):
    """A business rule was violated; the message is safe to show to the user."""
