"""Offline AI evaluation framework (LLD v1.10, Section 6.16). Test code only.

Nothing here is imported by the application. It reads production prompts, validators,
the gateway and the tools, and never changes them. The only provider available in this
phase is ``FAKE_OFFLINE``: scripted replies through the real gateway, with no network
access and no API key. Fake results are never evidence of model quality, so a fake run
can never pass (see ``docs/07-AI-EVALUATION-FRAMEWORK.md``).
"""

EVALUATOR_VERSION = "eval-framework-0.1.0-offline"
