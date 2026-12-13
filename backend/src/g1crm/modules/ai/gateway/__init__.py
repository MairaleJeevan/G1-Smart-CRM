"""Claude gateway (LLD 6.3): the only package that imports ``anthropic`` (contract C5).

Deliberately empty: importing a submodule (``policy``, ``requests``) must not load the SDK.
"""
