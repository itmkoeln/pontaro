"""Binary TNBU UniFi Inform packet encoder and decoder (AES-128-GCM & AES-128-CBC)."""

from __future__ import annotations

import json
import os
import struct
import zlib
from dataclasses import dataclass
from typing import Any, Literal

from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MAGIC = b"TNBU"
HEADER_FORMAT = ">4sI6sH16sII"
HEADER_LENGTH = struct.calcsize(HEADER_FORMAT)  # 40 bytes

# MD5("ubnt") — hardcoded UniFi pre-adoption default key
DEFAULT_AUTHKEY_HEX = "ba86f2bbe107c7c57eb5f2690775c712"

FLAG_ENCRYPTED = 0x0001
FLAG_COMPRESSED_ZLIB = 0x0002
FLAG_COMPRESSED_SNAPPY = 0x0004
FLAG_GCM = 0x0008


class InformPacketError(ValueError):
    """Raised when a TNBU packet is malformed or fails decryption/authentication."""


@dataclass(frozen=True)
class InformPacket:
    mac: str
    flags: int
    payload: dict[str, Any]
    version: int = 0
    data_version: int = 1


def mac_to_bytes(mac: str) -> bytes:
    cleaned = mac.replace(":", "").replace("-", "").replace(".", "").lower()
    if len(cleaned) != 12:
        raise InformPacketError(f"Invalid MAC address: {mac!r}")
    return bytes.fromhex(cleaned)


def bytes_to_mac(raw: bytes) -> str:
    if len(raw) != 6:
        raise InformPacketError(f"Invalid MAC byte length: {len(raw)}")
    return ":".join(f"{b:02x}" for b in raw)


def _key_bytes(authkey_hex: str) -> bytes:
    try:
        key = bytes.fromhex(authkey_hex.strip())
    except ValueError as exc:
        raise InformPacketError("Authkey must be valid hexadecimal") from exc
    if len(key) != 16:
        raise InformPacketError(f"UniFi authkey must be 16 bytes (32 hex chars), got {len(key)} bytes")
    return key


def encode_packet(
    mac: str,
    payload: dict[str, Any],
    authkey_hex: str = DEFAULT_AUTHKEY_HEX,
    *,
    cipher: Literal["gcm", "cbc"] = "gcm",
    compress: bool = True,
    version: int = 0,
    data_version: int = 1,
) -> bytes:
    """Encode and encrypt a JSON payload into a binary TNBU UniFi Inform packet."""
    key = _key_bytes(authkey_hex)
    mac_bytes = mac_to_bytes(mac)

    plaintext = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    flags = FLAG_ENCRYPTED

    if compress:
        plaintext = zlib.compress(plaintext)
        flags |= FLAG_COMPRESSED_ZLIB

    iv = os.urandom(16)

    if cipher == "gcm":
        flags |= FLAG_GCM
        # In AES-GCM, ciphertext length is len(plaintext) + 16-byte authentication tag.
        # The 40-byte TNBU header (with exact payload_len) is used as AAD.
        payload_len = len(plaintext) + 16
        header = struct.pack(
            HEADER_FORMAT,
            MAGIC,
            version,
            mac_bytes,
            flags,
            iv,
            data_version,
            payload_len,
        )
        aesgcm = AESGCM(key)
        ciphertext = aesgcm.encrypt(iv, plaintext, header)
        return header + ciphertext

    if cipher == "cbc":
        padder = padding.PKCS7(128).padder()
        padded = padder.update(plaintext) + padder.finalize()
        encryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
        ciphertext = encryptor.update(padded) + encryptor.finalize()
        header = struct.pack(
            HEADER_FORMAT,
            MAGIC,
            version,
            mac_bytes,
            flags,
            iv,
            data_version,
            len(ciphertext),
        )
        return header + ciphertext

    raise InformPacketError(f"Unsupported cipher mode: {cipher!r}")


def decode_packet(
    raw: bytes,
    authkey_hex: str = DEFAULT_AUTHKEY_HEX,
) -> InformPacket:
    """Decode and decrypt a binary TNBU UniFi Inform packet."""
    if len(raw) < HEADER_LENGTH:
        raise InformPacketError(f"Packet too short: {len(raw)} < {HEADER_LENGTH} bytes")

    header = raw[:HEADER_LENGTH]
    magic, version, mac_bytes, flags, iv, data_version, payload_len = struct.unpack(
        HEADER_FORMAT, header
    )

    if magic != MAGIC:
        raise InformPacketError(f"Invalid magic header: {magic!r}, expected {MAGIC!r}")

    body = raw[HEADER_LENGTH : HEADER_LENGTH + payload_len]
    if len(body) != payload_len:
        raise InformPacketError(
            f"Truncated payload: expected {payload_len} bytes, got {len(body)} bytes"
        )

    if flags & FLAG_ENCRYPTED:
        key = _key_bytes(authkey_hex)
        if flags & FLAG_GCM:
            try:
                aesgcm = AESGCM(key)
                data = aesgcm.decrypt(iv, body, header)
            except Exception as exc:
                raise InformPacketError("AES-128-GCM decryption/authentication failed") from exc
        else:
            if len(body) % 16 != 0:
                raise InformPacketError("AES-128-CBC payload is not a multiple of 16 bytes")
            try:
                decryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
                padded = decryptor.update(body) + decryptor.finalize()
                unpadder = padding.PKCS7(128).unpadder()
                data = unpadder.update(padded) + unpadder.finalize()
            except Exception as exc:
                raise InformPacketError("AES-128-CBC decryption/unpadding failed") from exc
    else:
        data = body

    if flags & FLAG_COMPRESSED_ZLIB:
        try:
            data = zlib.decompress(data)
        except zlib.error as exc:
            raise InformPacketError("Zlib decompression failed") from exc
    elif flags & FLAG_COMPRESSED_SNAPPY:
        raise InformPacketError("Snappy compression (flag 0x04) is not supported")

    try:
        parsed = json.loads(data.decode("utf-8"))
    except Exception as exc:
        raise InformPacketError("Decoded inform payload is not valid JSON") from exc

    if not isinstance(parsed, dict):
        raise InformPacketError("Decoded inform JSON payload must be an object")

    return InformPacket(
        mac=bytes_to_mac(mac_bytes),
        flags=flags,
        payload=parsed,
        version=version,
        data_version=data_version,
    )
