"""UniFi Inform protocol package."""

from unifi_bridge.protocol.packet import (
    DEFAULT_AUTHKEY_HEX,
    FLAG_COMPRESSED_SNAPPY,
    FLAG_COMPRESSED_ZLIB,
    FLAG_ENCRYPTED,
    FLAG_GCM,
    HEADER_LENGTH,
    MAGIC,
    InformPacket,
    decode_packet,
    encode_packet,
)

__all__ = [
    "DEFAULT_AUTHKEY_HEX",
    "FLAG_COMPRESSED_SNAPPY",
    "FLAG_COMPRESSED_ZLIB",
    "FLAG_ENCRYPTED",
    "FLAG_GCM",
    "HEADER_LENGTH",
    "MAGIC",
    "InformPacket",
    "decode_packet",
    "encode_packet",
]
