"""Pluggable domain and client EnvironmentPack modules."""

from ..pack import PackRegistry
from .airline_sample import AirlineSamplePack
from .klm_sample import KlmSamplePack


def default_registry() -> PackRegistry:
    """Create a PackRegistry populated with built-in sample packs."""
    registry = PackRegistry()
    registry.register(AirlineSamplePack())
    registry.register(KlmSamplePack())
    return registry


__all__ = ["AirlineSamplePack", "KlmSamplePack", "default_registry"]
