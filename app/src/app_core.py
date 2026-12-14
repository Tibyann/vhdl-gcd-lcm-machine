# app_core.py
# Logika internal buat helper

from dataclasses import dataclass
from math import gcd, lcm
from pathlib import Path


@dataclass(frozen=True)
class InputSet:
    a: int
    b: int
    c: int

# Nilai integer maximum XX bit = 2^(XX) - 1
def maximum_for_bits(bit_size: int) -> int:
    return (1 << bit_size) - 1

# Compare input & nilai max
def _decimal_exceeds(token: str, maximum: int) -> bool:
    normalized = token.lstrip("0") or "0"
    if len(normalized) > len(str(maximum)):
        return True
    return int(normalized) > maximum

# Cek input
def validate_number(value: str, bit_size: int) -> str | None:
    value = value.strip()
    if not value:
        return "Input a number"
    if "-" in value:
        return "Cannot be negative"
    if not value.isascii() or not value.isdigit():
        return "Invalid number"
    if _decimal_exceeds(value, maximum_for_bits(bit_size)):
        return f"Maximum for {bit_size} bit is {maximum_for_bits(bit_size)}"
    return None

# Ambil input dari file
def load_input_sets(path: str | Path, bit_size: int) -> list[InputSet]:
    maximum = maximum_for_bits(bit_size)
    input_sets: list[InputSet] = []
    with Path(path).open("r", encoding="utf-8-sig") as source:
        for line_number, line in enumerate(source, start=1):
            tokens = line.split()
            if not tokens:
                continue
            if len(tokens) != 3:
                raise ValueError(
                    f"Line {line_number} must contain exactly three values: A B C"
                )
            for token in tokens:
                if not token.isascii() or not token.isdigit():
                    raise ValueError(f"Line {line_number} contains an invalid number")
                if _decimal_exceeds(token, maximum):
                    raise ValueError(
                        f"Line {line_number} contains a number above the "
                        f"{bit_size}-bit maximum"
                    )
            input_sets.append(
                InputSet(*(int(token.lstrip("0") or "0") for token in tokens))
            )

    if not input_sets:
        raise ValueError("Input file contains no sets")
    return input_sets

# Encode ABC ke format UART
def encode_input_set(
    input_set: InputSet, bit_size: int, algorithm: str
) -> bytes:
    width = maximum_for_bits(bit_size) + 1
    values = (input_set.a, input_set.b, input_set.c)

    if algorithm == "ASCII":
        return " ".join(str(value) for value in values).encode("ascii")

    bytes_per_value = bit_size // 8
    return b"".join(value.to_bytes(bytes_per_value, "big") for value in values)

# GCD/LCM lokal buat verifikasi
def calculate_gcd_lcm(input_set: InputSet) -> tuple[int, int]:
    values = (input_set.a, input_set.b, input_set.c)
    return gcd(*values), lcm(*values)

# Formatter output
def format_batch_result_row(
    input_set: InputSet,
    gcd_value: int,
    lcm_value: int,
    elapsed_ms: float,
    verify_gcd: bool,
    verify_lcm: bool,
    code_elapsed_ms: float,
) -> str:
    return (
        f"{input_set.a}\t{input_set.b}\t{input_set.c}\t"
        f"{lcm_value}\t{gcd_value}\t{elapsed_ms:.3f}\t"
        f"{verify_gcd}\t{verify_lcm}\t{code_elapsed_ms:.6f}\n"
    )

# Formatter RX
class ResultFrameParser:

    # Jumlah bit GCD = bit input, jumlah bit LCM = 3 x bit input
    def __init__(self, bit_size: int) -> None:
        maximum_for_bits(bit_size)
        self.gcd_bytes = bit_size // 8
        self.lcm_bytes = self.gcd_bytes * 3
        self.buffer = bytearray()
        self.complete = False

    def reset(self) -> None:
        self.buffer.clear()
        self.complete = False

    def feed(self, data: bytes) -> list[tuple[str, int]]:
        if self.complete:
            return []
        self.buffer.extend(data)
        frame_size = self.gcd_bytes + self.lcm_bytes
        if len(self.buffer) < frame_size:
            return []

        gcd_value = int.from_bytes(self.buffer[: self.gcd_bytes], "big")
        lcm_value = int.from_bytes(self.buffer[self.gcd_bytes : frame_size], "big")
        self.buffer.clear()
        self.complete = True
        return [("GCD", gcd_value), ("LCM", lcm_value)]
