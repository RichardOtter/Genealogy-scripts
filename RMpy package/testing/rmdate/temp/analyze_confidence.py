#!/usr/bin/env python
"""Analyze where confidence is stored in SortDate."""

import sys
sys.path.insert(0, '..')
import RMpy.RMDate as RMDate

test_cases = [
    (9, 'D.+19210113.A+00000000..', 'Expected to have confidence A'),  
    (13, 'D.+19210113.S+00000000..', 'Expected to have confidence S'),
    (93, 'D.+19210113.C+00000000..', 'Expected to have confidence C'),
]

for event_id, expected_rmdate, note in test_cases:
    # Parse the confidence from the expected RMDate
    conf1 = expected_rmdate[11:12]  # Character at position 11
    
    print(f"\nEvent {event_id}: {note}")
    print(f"  Expected RMDate: {expected_rmdate}")
    print(f"  Confidence1: '{conf1}'")
    
    # Convert to SortDate
    sortdate = RMDate.RMDate_str_TO_RMSortDate_int(expected_rmdate)
    print(f"  SortDate: {sortdate}")
    print(f"  SortDate (hex): 0x{sortdate:016X}")
    
    # Convert back
    result_rmdate = RMDate.RMSortDate_int_TO_RMDate_str(sortdate)
    print(f"  Result RMDate: {result_rmdate}")
    
    # Compare
    if result_rmdate == expected_rmdate:
        print("  ✓ MATCH")
    else:
        print(f"  ✗ MISMATCH")
        print(f"    Expected: {expected_rmdate}")
        print(f"    Got:      {result_rmdate}")
        
        # Show character-by-character diff
        for i, (e, r) in enumerate(zip(expected_rmdate, result_rmdate)):
            if e != r:
                print(f"    Position {i}: expected '{e}' got '{r}'")

# Also analyze the bit structure
print("\n\n=== BIT STRUCTURE ANALYSIS ===")
sortdate = RMDate.RMDate_str_TO_RMSortDate_int('D.+19210113.A+00000000..')
print(f"SortDate: {sortdate}")
print(f"Binary: {bin(sortdate)}")

# Extract all the parts like the function does
y1     = (sortdate >> 49) & 0x3FFF   # 14 bits
month1 = (sortdate >> 45) & 0xF     # 4 bits
day1   = (sortdate >> 39) & 0x3F    # 6 bits
y2     = (sortdate >> 20) & 0x3FFF  # 14 bits
month2 = (sortdate >> 16) & 0xF     # 4 bits
day2   = (sortdate >> 10) & 0x3F    # 6 bits
offset = sortdate & 0x3FF           # 10 bits

print(f"\ny1: {y1:014b} ({y1})")
print(f"month1: {month1:04b} ({month1})")
print(f"day1: {day1:06b} ({day1})")
print(f"y2: {y2:014b} ({y2})")
print(f"month2: {month2:04b} ({month2})")
print(f"day2: {day2:06b} ({day2})")
print(f"offset: {offset:010b} ({offset})")

# What about the remaining bits?
used_bits = (14 + 4 + 6 + 14 + 4 + 6 + 10)
print(f"\nUsed bits: {used_bits}")
print(f"Remaining bits: {64 - used_bits}")
print(f"Remaining bits positions: bits {64-used_bits} to 63")

# Check what's in the unused bits
unused_mask = ((1 << (64 - used_bits)) - 1) << used_bits
print(f"Unused bits value: {(sortdate & unused_mask) >> used_bits}")
