import re
from collections.abc import Iterable

from pdd.models import LawReference


ARTICLE = re.compile(r"^\d{1,3}(?:-\d+)?\.\s")
SUBPOINT = re.compile(r"^\d+(?:-\d+)?\)\s*")


def parent_contexts(references: Iterable[LawReference]) -> dict[int, list[LawReference]]:
    """Associate each list item with its actual headings in the official document."""
    ordered = sorted(references, key=lambda item: (item.language, item.source_order, item.pk))
    contexts = {}
    previous_group = None
    outer = nested = None
    for item in ordered:
        group = item.language, item.title, item.article_number
        text = item.text.strip()
        if group != previous_group or ARTICLE.match(text):
            outer = nested = None
        previous_group = group

        if SUBPOINT.match(text):
            if outer:
                contexts[item.pk] = [outer]
            nested = item if text.endswith(":") else None
        elif text.endswith(":"):
            # A second list in the same article may have a different introductory sentence.
            outer = item
            nested = None
        elif text[:1].islower() or (text[:1].isdigit() and "разметка" not in item.title.casefold()):
            parents = [heading for heading in (outer, nested) if heading]
            if parents:
                contexts[item.pk] = parents
        else:
            # A standalone sentence after a list, e.g. the rule on being dazzled by headlights.
            nested = None
    return contexts
