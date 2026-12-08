#!/usr/bin/env python
"""Check bits 34-38 for confidence storage."""

import sys
sys.path.insert(0, '..')

# Check what's in bits 34-38
sortdate = 6710968743111950348  # From our earlier test

print(f"SortDate: {sortdate}")
print(f"Hex: 0x{sortdate:016X}")
print(f"Binary: {bin(sortdate)}")

# Extract bits 34-38 (5 bits)
bits_34_38 = (sortdate >> 34) & 0x1F
print(f"\nBits 34-38: {bits_34_38} = 0b{bits_34_38:05b}")

# Let's also check what the current code extracts
y1 = (sortdate >> 49) & 0x3FFF
m1 = (sortdate >> 45) & 0xF
d1 = (sortdate >> 39) & 0x3F
y2 = (sortdate >> 20) & 0x3FFF
m2 = (sortdate >> 16) & 0xF
d2 = (sortdate >> 10) & 0x3F
offset = sortdate & 0x3FF

print(f"\nCurrent extractions:")
print(f"y1: {y1}, m1: {m1}, d1: {d1}")
print(f"y2: {y2}, m2: {m2}, d2: {d2}")
print(f"offset: {offset}")

print(f"\nBits 34-38 value: {bits_34_38}")
print("This appears to be unused in current encoding")
