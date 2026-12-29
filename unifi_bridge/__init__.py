"""UniFi Bridge: Multi-vendor UniFi Inform Proxy Daemon."""

from unifi_bridge.version import BUILD_NUMBER, FULL_VERSION, VERSION_STRING

__version__ = VERSION_STRING
__build__ = BUILD_NUMBER
__full_version__ = FULL_VERSION

__all__ = ["__build__", "__full_version__", "__version__"]
