from dataclasses import dataclass
from collections.abc import Sequence
from urllib.parse import urlparse

from pdd.models import LawReference
from pdd.services.retrieval import tokenize


TRUSTED_SOURCE_HOSTS = {"adilet.zan.kz", "old.adilet.zan.kz", "www.adilet.zan.kz"}


@dataclass(frozen=True)
class GuardrailResult:
    decision: str
    risk_score: float
    reasons: tuple[str, ...]


class GroundingGuardrail:
    """Block answers that cannot be traced to a trusted official clause."""

    def __init__(self, threshold: float = 0.25):
        self.threshold = threshold

    def evaluate(
        self,
        answer: str,
        reference: LawReference | Sequence[LawReference] | None,
    ) -> GuardrailResult:
        reasons: list[str] = []
        if reference is None:
            return GuardrailResult("block", 1.0, ("missing_reference",))

        references = (
            list(reference)
            if isinstance(reference, Sequence) and not isinstance(reference, LawReference)
            else [reference]
        )
        if not references:
            return GuardrailResult("block", 1.0, ("missing_reference",))
        source_hosts = {
            (urlparse(item.source_url).hostname or "").lower() for item in references
        }
        if any(host not in TRUSTED_SOURCE_HOSTS for host in source_hosts):
            reasons.append("untrusted_source")

        answer_tokens = tokenize(answer)
        source_tokens = set().union(*(tokenize(item.text) for item in references))
        unsupported = answer_tokens - source_tokens
        unsupported_ratio = len(unsupported) / max(len(answer_tokens), 1)
        if unsupported_ratio > self.threshold:
            reasons.append("answer_not_grounded")

        risk_score = min(1.0, unsupported_ratio + (0.75 if "untrusted_source" in reasons else 0))
        return GuardrailResult("block" if reasons else "allow", risk_score, tuple(reasons))
