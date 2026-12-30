"""
Pure-Python WebAssembly v1 Binary Encoder.
Implements LEB128 encoding, section framing, and W3C WASM opcodes.
"""

import struct
from typing import List, Sequence

# Magic header & version 1
WASM_MAGIC = b"\x00asm"
WASM_VERSION = b"\x01\x00\x00\x00"

# Value types
VAL_I32 = 0x7F
VAL_F64 = 0x7C
BLOCK_VOID = 0x40

# Section IDs
SEC_TYPE = 1
SEC_IMPORT = 2
SEC_FUNCTION = 3
SEC_MEMORY = 5
SEC_GLOBAL = 6
SEC_EXPORT = 7
SEC_CODE = 10
SEC_DATA = 11

# Export / Import kinds
KIND_FUNC = 0x00
KIND_MEMORY = 0x02

# Control flow opcodes
OP_BLOCK = 0x02
OP_LOOP = 0x03
OP_IF = 0x04
OP_ELSE = 0x05
OP_END = 0x0B
OP_BR = 0x0C
OP_BR_IF = 0x0D
OP_RETURN = 0x0F
OP_CALL = 0x10
OP_DROP = 0x1A

# Local & Global variables
OP_LOCAL_GET = 0x20
OP_LOCAL_SET = 0x21
OP_LOCAL_TEE = 0x22
OP_GLOBAL_GET = 0x23
OP_GLOBAL_SET = 0x24

# Linear memory loads & stores
OP_I32_LOAD = 0x28
OP_F64_LOAD = 0x2B
OP_I32_STORE = 0x36
OP_F64_STORE = 0x39

# Constants
OP_I32_CONST = 0x41
OP_F64_CONST = 0x44

# i32 ops
OP_I32_EQZ = 0x45
OP_I32_ADD = 0x6A
OP_I32_MUL = 0x6C
OP_I32_REM_S = 0x6F

# f64 comparisons
OP_F64_EQ = 0x61
OP_F64_NE = 0x62
OP_F64_LT = 0x63
OP_F64_GT = 0x64
OP_F64_LE = 0x65
OP_F64_GE = 0x66

# f64 arithmetic
OP_F64_NEG = 0x9A
OP_F64_ADD = 0xA0
OP_F64_SUB = 0xA1
OP_F64_MUL = 0xA2
OP_F64_DIV = 0xA3

# Conversions
OP_I32_TRUNC_F64_S = 0xAA
OP_I32_TRUNC_F64_U = 0xAB
OP_F64_CONVERT_I32_S = 0xB7
OP_F64_CONVERT_I32_U = 0xB8


def encode_uleb128(value: int) -> bytes:
    """Encode an unsigned integer using LEB128."""
    if value < 0:
        raise ValueError(f"ULEB128 requires non-negative integer, got {value}")
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        if value != 0:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            break
    return bytes(out)


def encode_sleb128(value: int) -> bytes:
    """Encode a signed integer using LEB128."""
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        if (value == 0 and (byte & 0x40) == 0) or (value == -1 and (byte & 0x40) != 0):
            out.append(byte)
            break
        out.append(byte | 0x80)
    return bytes(out)


def encode_f64(value: float) -> bytes:
    """Encode a 64-bit IEEE-754 float in little-endian."""
    return struct.pack("<d", float(value))


def encode_str(text: str) -> bytes:
    """Encode a length-prefixed UTF-8 string."""
    raw = text.encode("utf-8")
    return encode_uleb128(len(raw)) + raw


def encode_vec(items: Sequence[bytes]) -> bytes:
    """Encode a length-prefixed vector of encoded items."""
    return encode_uleb128(len(items)) + b"".join(items)


def encode_section(section_id: int, payload: bytes) -> bytes:
    """Frame a WebAssembly section with its ID and byte length."""
    return bytes([section_id]) + encode_uleb128(len(payload)) + payload


def encode_func_type(params: Sequence[int], results: Sequence[int]) -> bytes:
    """Encode a WebAssembly function signature."""
    return bytes([0x60]) + encode_uleb128(len(params)) + bytes(params) + encode_uleb128(len(results)) + bytes(results)
