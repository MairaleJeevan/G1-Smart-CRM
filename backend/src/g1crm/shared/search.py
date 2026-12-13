"""Start-of-word text search (FRD LEAD-05; LLD 2.6.3, 3.6 ``q``).

Every word of the query must start some word of the searched fields. The SQL repositories
do the same with their generated ``search_text`` columns.
"""

import re
from typing import Final

MIN_QUERY_LENGTH: Final = 2
MAX_QUERY_LENGTH: Final = 100


def matches_words(query: str, *texts: str | None) -> bool:
    words = [w for text in texts if text for w in re.split(r"[\s@.,()+/-]+", text.lower()) if w]
    return all(any(w.startswith(q) for w in words) for q in query.lower().split())
