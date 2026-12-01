"""Provider-neutral malware/content scanning boundary.

A host may inject a scanner implementation. No scanner is bundled or enabled
implicitly; an absent, unavailable, or failing scanner must leave uploads
quarantined and unavailable for download.
"""
from typing import Literal, Protocol, runtime_checkable

ScanVerdict = Literal["clean", "infected", "unavailable"]


@runtime_checkable
class ContentScanner(Protocol):
    """Trusted host-provided scanner contract; never trust client scan claims."""

    def scan(self, content: bytes, *, media_type: str) -> ScanVerdict: ...
