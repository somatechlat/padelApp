"""Accessors for the shared club configuration (business logic stays here)."""

from apps.common.models import SiteConfig


def site_config() -> SiteConfig:
    """The singleton configuration row (created with defaults on first use).

    One call site shape for every consumer — views, services and emails all
    read the same row instead of hard-coding durations, limits or roles.
    """
    return SiteConfig.load()
