"""Translation between the AI gateway's feature names and ``ai_logs.feature`` (LLD 2.3.10).

The gateway policy (``ai.gateway.policy.AIFeature``) says ``scoring``; the database value
set says ``lead_scoring``. The map is one-to-one in both directions.
"""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from g1crm.modules.ai.gateway.policy import AIFeature
from g1crm.modules.ai.repository.models import AILogFeature

FEATURE_TO_DB: Final[Mapping[AIFeature, AILogFeature]] = MappingProxyType(
    {
        AIFeature.SCORING: AILogFeature.LEAD_SCORING,
        AIFeature.FOLLOWUP: AILogFeature.FOLLOWUP,
        AIFeature.ASSISTANT: AILogFeature.ASSISTANT,
    }
)
FEATURE_FROM_DB: Final[Mapping[AILogFeature, AIFeature]] = MappingProxyType(
    {db: feature for feature, db in FEATURE_TO_DB.items()}
)


def feature_to_db(feature: AIFeature) -> str:
    return FEATURE_TO_DB[feature].value


def feature_from_db(value: str) -> AIFeature:
    return FEATURE_FROM_DB[AILogFeature(value)]
