"""Model gateways (LLD 6.3): the only package that imports ``anthropic`` (contract C5).

``port`` is the contract; ``client`` (Claude) and ``ollama`` (local demonstrations) implement it.

Deliberately empty: importing a submodule (``policy``, ``requests``) must not load the SDK.
"""
