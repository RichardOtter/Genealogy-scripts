#!/usr/bin/env python
"""Check bit usage."""

import sys
sys.path.insert(0, '..')
import RMpy.RMDate as RMDate

# Test a simple date
rmdate = 'D.+19210113..+00000000..'
sortdate = RMDate.RMDate_str_TO_RMSortDate_int(rmdate)

print(f"RMDate: {rmdate}")
print(f"SortDate: {sortdate}")
print(f"Binary: {bin(sortdate)}")
print(f"Hex: 0x{sortdate:016X}")

# Extract fields as the decode function would
y1_mask = 0x7FFF
y1 = (sortdate >> 49) & y1_mask
print(f"\nExtracted with 0x7FFF mask: y1 = {y1} = 0b{y1:015b}")

# Try with 0x3FFF
y1_mask2 = 0x3FFF
y1_2 = (sortdate >> 49) & y1_mask2
print(f"Extracted with 0x3FFF mask: y1 = {y1_2} = 0b{y1_2:014b}")

# What's in bit 63?
bit63 = (sortdate >> 63) & 1
print(f"\nBit 63: {bit63}")
bit62 = (sortdate >> 62) & 1
print(f"Bit 62: {bit62}")

# What is bits 60-63?
bits_60_63 = (sortdate >> 60) & 0xF
print(f"Bits 60-63: 0x{bits_60_63:X}")

# Manual binary inspection
print(f"\nManual bit inspection (top 10 bits):")
for i in range(63, 53, -1):
    print(f"Bit {i}: {(sortdate >> i) & 1}")
