import sys
from pathlib import Path
sys.path.append( r'.' )

import RMpy.common as RMc  # type: ignore

#from enum import Enum
import enum
from datetime import date
from typing import Optional



# RM Internal Date structure
# organized as characters, numbered from left, origin 0
# 24 chars total (except for types: . and T)
# 2 chars  type & structure
# 11 chars part 1
# 11 chars part 2

#   0123456789A123456789B1234
#   0       1   type
#   1       1   structure
# part 1
#   2       1   BC-AD  (+ or -)
#   3-10    8   YYYYMMDD
#   11      1   slash date (. or /)
#   12      1   confidence
# part 2
#   13      1   BC-AD  (+ or -)
#   14-21   8   YYYYMMDD
#   22      1   slash date (. or /)
#   23      1   confidence

# if structure does not use a part 2, then part 2= "+00000000.."

# eg    D.+20250216..+00000000..

# all RM External human readable formats (from RM v9 preferences)
#  10 Jan 1959
#  Jan 10, 1959
#  10 January 1950
#  January 10, 1959
#  10 JAN 1959
#  JAN 10, 1950
#  10 JANUARY 1950
#  JANUARY 10, 1950

# Sort Dates
# Organized as bits, numbered from the right, origin 0

# SYYYYYYYYYYYYYYMMMMDDDDDD-----YYYYYYYYYYYYYYMMMMDDDDDDFFFFFFFFFF

# num of bits: 1 sign, 14 year, 4 month, 6 day, 5 unused, 14 year, 4 month, 6 day, 10 flag

# S YYYYYYYYYYYYYY MMMM DDDDDD ----- YYYYYYYYYYYYYY MMMM DDDDDD FFFFFFFFFF
# 3 21F987654321E9 8765 4321D9 87654 321C987654321B 9876 54321A 9876543210

# Part 1 (P1) and Part 2 (P2) date,
# P2-M&D=1      0xFFC00                                        11111111110000000000
# P2-Y&M&D =1   0x3FFFFFC00                    001111111111111111111111110000000000
# P1-M&D =1     0x1FF8<<36     0001111111111000000000000000000000000000000000000000

# RMDate '.'  and 'Tanytext' both => RMSortDate 9223372036854775807

# ===================================================DIV60==
def now_RMDate()-> str:
    return RMDate_str_TO_ISO_str(str(date.today()))


# ===================================================DIV60==
def now_RMSortDate()-> int:
    return RMDate_str_TO_RMSortDate_int(RMDate_str_TO_ISO_str(str(date.today())))


# ===================================================DIV60==
def RMDate_str_TO_ISO_str(DateStr : str)-> str:
    # ISO date to RMDate str

    # form is Format.LONG, Format.SHORT
    # may want to first implement with strict canonical format and
    # later implement logic found in RM to interpret strings.

    # Take the inout string and parse it with assumed format

    if (len(DateStr) != 10
        or DateStr[4] != '-'
        or DateStr[7] != '-' ):
        raise RMc.RM_Py_Exception("ToRMDate: only YYYY-MM-DD format allowed.")

    YYYY = DateStr[0:4]
    MM = DateStr[5:7]
    DD = DateStr[8:10]

    if ( int(YYYY) < 1
        or int(MM) > 12
        or int(MM) < 1
        or int(DD) > 31
        or int (DD) < 1 ):
        raise RMc.RM_Py_Exception("ToRMDate: integers out of allowed range.")

#            0123   4567   89   A1    23456789B1234
    return  'D.+' + YYYY + MM + DD + '..+00000000..'


def _ordinal_str(number: int) -> str:
    if number % 100 in (11, 12, 13):
        suffix = 'th'
    else:
        suffix = {1: 'st', 2: 'nd', 3: 'rd'}.get(number % 10, 'th')
    return f"{number}{suffix}"


def _quaker_sort_fields(year: int, month: int, double_date: bool) -> tuple[int, int]:
    if month < 0 or month > 12:
        raise Exception("Malformed Quaker Date: month out of range")
    if year == 0 and month:
        raise Exception(
            "Cannot sort Quaker month without a year: calendar convention is ambiguous"
        )

    if year and year < 1752:
        if month in {11, 12}:
            year += 1
        if month:
            month = ((month + 1) % 12) + 1
    if double_date and year:
        year += 1
    return year, month


def _quaker_year_str(year: int, double_date: bool, is_bc: bool) -> str:
    if year == 0:
        if double_date:
            raise Exception("Malformed Quaker date: double date has no year")
        return ""

    year_text = str(abs(year))
    if double_date:
        next_year = abs(year) + 1
        if abs(year) // 10 == next_year // 10:
            suffix = str(next_year % 10)
        elif abs(year) // 100 == next_year // 100:
            suffix = f"{next_year % 100:02d}"
        else:
            suffix = f"{next_year:04d}"
        year_text += f"/{suffix}"

    if is_bc:
        year_text += " BC"
    return year_text


def _quaker_part(rmdate: str, base: int, style) -> tuple[str, int, int, int, str]:
    sign = rmdate[base]
    if sign not in {'+', '-'}:
        raise Exception("Malformed Quaker Date: year indicator")

    try:
        year = int(rmdate[base + 1:base + 5])
        month = int(rmdate[base + 5:base + 7])
        day = int(rmdate[base + 7:base + 9])
    except ValueError as ve:
        raise Exception("Malformed Quaker Date: invalid date fields") from ve

    if month > 12 or day > 31:
        raise Exception("Malformed Quaker Date: date field out of range")

    date_separator = rmdate[base + 9]
    if date_separator not in {'.', '/'}:
        raise Exception("Malformed Quaker Date: double-date indicator")
    double_date = date_separator == '/'

    confidence_data = RMdate_confidence()
    confidence = confidence_data.get_str(
        confidence_data.get_enum_from_symbol(rmdate[base + 10]),
        style
    )
    date_parts = []
    if day:
        day_text = f"{day}da" if style == Format.SHORT else f"{_ordinal_str(day)} da"
        date_parts.append(day_text)
    if month:
        month_text = f"{month}mo" if style == Format.SHORT else f"{_ordinal_str(month)} mo"
        date_parts.append(month_text)
    year_text = _quaker_year_str(-year if sign == '-' else year, double_date, sign == '-')
    if year_text:
        date_parts.append(year_text)

    return ' '.join(date_parts), year, month, day, confidence


def _quaker_rmdate_to_en(rmdate: str, style) -> str:
    if len(rmdate) != 24:
        raise Exception("Malformed Quaker Date: wrong length")

    structure = RMdate_structure()
    struct_code = structure.get_enum_from_symbol(rmdate[1])
    date1, _, _, _, confidence1 = _quaker_part(rmdate, 2, style)
    date2, year2, month2, day2, confidence2 = _quaker_part(rmdate, 13, style)
    is_single = year2 == 0 and month2 == 0 and day2 == 0 and rmdate[13] == '+'

    if is_single and structure.get_num_from_enum(struct_code) != 1:
        raise Exception("Malformed Quaker date: conflict between structure and second date")

    result = (
        structure.get_str_1(struct_code, style)
        + confidence1
        + date1
    )
    if not is_single:
        result += (
            structure.get_str_2(struct_code, style)
            + confidence2
            + date2
        )
    return result


# ===================================================DIV60==
def RMDate_str_TO_en_str(RMDate : str, form)-> str:
    # RMDate str to English str

    # form is Format.LONG, Format.SHORT

    char_0_1 = RMDate[0:1]
    quarter_date = False
    if char_0_1 == 'T':
        return RMDate[1:]
    elif char_0_1 == 'Q':
        return _quaker_rmdate_to_en(RMDate, form)
    elif char_0_1 == 'R':
        quarter_date = True
    elif char_0_1 == '.':
        return ""
    elif char_0_1 == 'D':
        pass  # continue and process D type below
    else:
        raise Exception("Malformed RM Date: unsupported start character")

    # Process D type dates

    if len(RMDate) != 24:
        raise Exception("Malformed RM Date: wrong length")

    if RMDate[11:12] == '/' or  RMDate[22:23] == '/':
        raise Exception("Slash dates not yet supported")

    char_1_2 = RMDate[1:2]
    data_s = RMdate_structure()
    StructCodeE = data_s.get_enum_from_symbol(char_1_2)

    char_2_3 = RMDate[2:3]
    if char_2_3 == '-':
        bc_ad_1 = ' BC'
    elif char_2_3 == '+':
        bc_ad_1 = ''
    else:
        raise Exception("Malformed RM Date: bc_ad_1 indicator")

    try:
        year_1 = (RMDate[3:7]).lstrip("0")
        month_1_i = int(RMDate[7:9])
        day_1 = RMDate[9:11].lstrip("0")
    except ValueError as ve:
        raise Exception("Malformed RM Date: Invalid characters in date 1")

    char_11_12 = RMDate[11:12]
    DoubleDate_1 = False
    if char_11_12 == '/':
        DoubleDate_1 = True
    elif char_11_12 != '.':
        raise Exception("Malformed RM Date: Double Date 1 indicator")

    char_12_13 = RMDate[12:13]
    data_c = RMdate_confidence()
    ConfidenceE_1 = data_c.get_enum_from_symbol(char_12_13)

    char_13_14 = RMDate[13:14]
    if char_13_14 == '-':
        bc_ad_2 = ' BC'
    elif char_13_14 == '+':
        bc_ad_2 = ''
    else:
        raise Exception("Malformed RM Date: bc_ad_2 indicator")

    # must be all 0 if not date range Confidence
    try:
        year_2 = RMDate[14:18].lstrip("0")
        month_2_i = int(RMDate[18:20])
        day_2 = RMDate[20:22].lstrip("0")
    except ValueError as ve:
        raise Exception("Malformed RM Date: Invalid characters in date 1")

    # complicated TODO
    char_22_23 = RMDate[22:23]
    DoubleDate_2 = False
    if char_22_23 == '/':
        DoubleDate_2 = True
    elif char_22_23 != '.':
        raise Exception("Malformed RM Date: Double Date 2 indicator")

    # only if 2nd date
    char_23_24 = RMDate[23:24]
    ConfidenceE_2 = data_c.get_enum_from_symbol(char_23_24)

    single_date = False
    if year_2 == '' and month_2_i == 0 and day_2 == '' and bc_ad_2 == '':
        single_date = True

    if single_date and data_s.get_num_from_enum(StructCodeE) != 1:
        raise Exception(
            "Malformed date: conflict between struct code & second date empty")

    month_trsp_1 = ''  # month's trailing space
    # Show ??? for missing month if day is present, regardless of year presence
    if day_1 != '' and month_1_i == 0:
        month_1_i = 13
    if day_1 != '':
        day_1 = day_1 + ' '
    if year_1 == '' or (year_1 != '' and month_1_i == 0):
        month_trsp_1 = ''
    else:
        month_trsp_1 = ' '

    if quarter_date and 1 <= month_1_i <= 4 and day_1 == '':
        month_1_str = _quarter_month_str(month_1_i, form)
    else:
        month_1_str = NumToMonthStr(month_1_i, form)
    fDate_1 = (data_s.get_str_1(StructCodeE, form) + data_c.get_str(ConfidenceE_1, form)
                + day_1 + month_1_str + month_trsp_1 + year_1 + bc_ad_1)

    month_trsp_2 = ''
    fDate = ''
    if single_date:
        fDate = fDate_1
    else:
        # Show ??? for missing month if day is present, regardless of year presence
        if day_2 != '' and month_2_i == 0:
            month_2_i = 13
        if day_2 != '':
            day_2 = day_2 + ' '
        if year_2 == '' or (year_2 != '' and month_2_i == 0):
            month_trsp_2 = ''
        else:
            month_trsp_2 = ' '
        if quarter_date and 1 <= month_2_i <= 4 and day_2 == '':
            month_2_str = _quarter_month_str(month_2_i, form)
        else:
            month_2_str = NumToMonthStr(month_2_i, form)
        fDate_2 = (data_s.get_str_2(StructCodeE, form) + data_c.get_str(ConfidenceE_2, form)
             + day_2 + month_2_str + month_trsp_2 + year_2 + bc_ad_2)
        fDate = fDate_1 + fDate_2

    return fDate


# ===================================================DIV60==
def RMDate_str_TO_RMSortDate_int(RMDate : str)-> int :
    # RMDate is an RM internal date string

    date_type = RMDate[0:1]
    if date_type == 'T':
        #  9223372036854775807    ( 2^63,  sign bit is 0, largest possible signed 64 bit int)
        return 0x7F_FF_FF_FF_FF_FF_FF_FF
    elif date_type == 'Q':
        pass
    elif date_type == 'R':
        pass
    elif date_type == '.':
        #  9223372036854775807    ( 2^63,  sign bit is 0, largest possible signed 64 bit int)
        return 0x7F_FF_FF_FF_FF_FF_FF_FF
    elif date_type == 'D':
        pass  # continue and process D type below
    else:
        raise Exception("Malformed RM Date: unsupported Type character")

    # Process D type dates

    date_type_slash_1 = RMDate[11:12] == '/'
    date_type_slash_2 = RMDate[22:23] == '/'
    if (date_type_slash_1 or date_type_slash_2) and date_type != 'Q':
        raise Exception("J-G / Slash dates not yet supported")

    try:
        # include +/- sign in year
        year_1 = int(RMDate[2:7])
        month_1 = int(RMDate[7:9])
        day_1 = int(RMDate[9:11])
    except ValueError as ve:
        raise Exception("Malformed RM Date: Invalid characters in date part 1  " + ve)
    try:
        # include +/- sign in year
        year_2 = int(RMDate[13:18])
        month_2 = int(RMDate[18:20])
        day_2 = int(RMDate[20:22])
    except ValueError as ve:
        raise Exception("Malformed RM Date: Invalid characters in date part 2  " + ve)

    if date_type == 'Q':
        year_1, month_1 = _quaker_sort_fields(year_1, month_1, date_type_slash_1)
        year_2, month_2 = _quaker_sort_fields(year_2, month_2, date_type_slash_2)
        date_type_slash_1 = False
        date_type_slash_2 = False

    if date_type == 'R':
        # RM stores quarter numbers; SortDate stores each quarter's first month.
        if 1 <= month_1 <= 4 and day_1 == 0:
            month_1 = (month_1 - 1) * 3 + 1
        if 1 <= month_2 <= 4 and day_2 == 0:
            month_2 = (month_2 - 1) * 3 + 1

    Char_1_2 = RMDate[1:2]
    struct_data = RMdate_structure()
    offset = struct_data.get_offset_from_symbol(Char_1_2)


    if year_1 == 0 and ((month_1 != 0) or (day_1 != 0)):
        # year 1 is 0 but either month or day present
        y1 =  0x3F_FF << 49   # a date with no year  16383<<49 = 9,222,809,086,901,354,496
    else:
        # Slash date is in Julian and sort date year must increased by 1
        y1 = (year_1 + 10000 + (1 if date_type_slash_1 else 0)) << 49

    if (offset == (27 + 0xFFC00) and month_1==0 and day_1==0 ):
        offset  = 27
        month_1 = 0xF
        day_1   = 0x3F
        y2      = 0x3FFF << 20
        month_2 = 0xF
        day_2   = 0x3F

    if (offset == (27 + 0xFFC00) and month_1!=0 and day_1==0 ):
        offset  = 27
        # month_1 = 0xF
        day_1   = 0x3F
        y2      = 0x3FFF << 20
        month_2 = 0xF
        day_2   = 0x3F

    if (offset == (27 + 0xFFC00) and month_1==0 and day_1!=0 ):
        offset  = 27
        month_1 = 0xF
        # day_1 stays as is
        y2      = 0x3FFF << 20
        month_2 = 0xF
        day_2   = 0x3F

    if (offset == (30 + 0xFFC00) and month_1==0 and day_1==0 ):
        offset  = 30
        month_1 = 0xF
        day_1   = 0x3F
        y2      = 0x3FFF << 20
        month_2 = 0xF
        day_2   = 0x3F

    if (offset == (30 + 0xFFC00) and month_1!=0 and day_1==0 ):
        offset  = 30
        # month_1 = 0xF
        day_1   = 0x3F
        y2      = 0x3FFF << 20
        month_2 = 0xF
        day_2   = 0x3F

    if (offset == (30 + 0xFFC00) and month_1==0 and day_1!=0 ):
        offset  = 30
        month_1 = 0xF
        # day_1 stays as is
        y2      = 0x3FFF << 20
        month_2 = 0xF
        day_2   = 0x3F

    if (offset == (31 + 0xFFC00) and month_1==0 and day_1==0 ):
        offset  = 31
        month_1 = 0xF
        day_1   = 0x3F
        y2      = 0x3FFF << 20
        month_2 = 0xF
        day_2   = 0x3F

    if (offset == (31 + 0xFFC00) and month_1!=0 and day_1==0 ):
        offset  = 31
        # month_1 = 0xF
        day_1   = 0x3F
        y2      = 0x3FFF << 20
        month_2 = 0xF
        day_2   = 0x3F

    if (offset == (31 + 0xFFC00) and month_1==0 and day_1!=0 ):
        offset  = 31
        month_1 = 0xF
        # day_1 stays as is
        y2      = 0x3FFF << 20
        month_2 = 0xF
        day_2   = 0x3F


    if year_2 == 0 and month_2 == 0 and day_2 == 0:
        y2 = 0x3FFF << 20        # 17178820608
    elif year_2 == 0 and ((month_2 != 0) or (day_2 != 0)):
        # year 2 is 0 but either month or day present
        # this step by RJO. Seems to work.TODO test
        y2 = (0x18EF + 10000) << 20
    else:
        y2 = (year_2 + 10000 + (1 if date_type_slash_2 else 0)) << 20
        # correction for julian year by RJO. TODO test

    return     (y1 + (month_1 << 45) + (day_1 << 39)
              + y2 + (month_2 << 16) + (day_2 << 10) + offset)


# ===================================================DIV60==
def RMSortDate_int_TO_RMDate_str(sd: int) -> str:
    """
    Inverse of RMDate_str_TO_RMSortDate_int(RMDate) for D-type, non-slash RM dates.
    Returns a 24-character RM internal date string.
    """

    # Special case: T / '.' types mapped to max 64-bit
    if sd == 0x7F_FF_FF_FF_FF_FF_FF_FF:
        # You mapped both 'T' and '.' here; we can't distinguish.
        # Choose '.' with completely empty dates.
        return "."

    # ---- Extract packed fields ----
    y1     = (sd >> 49) & 0x7FFF   # 15 bits
    month1 = (sd >> 45) & 0xF      # 4 bits
    day1   = (sd >> 39) & 0x3F     # 6 bits

    y2     = (sd >> 20) & 0x3FFF   # 14 bits
    month2 = (sd >> 16) & 0xF      # 4 bits
    day2   = (sd >> 10) & 0x3F     # 6 bits

    # Offset is stored in low 10 bits (normal case); special FROM/SINCE/AFT encoding handled separately
    offset_raw = sd & 0x3FF  # Only 10 bits (bits 0-9)

    # ---- Undo special FROM/SINCE/AFT encoding for offset 27 + 0xFFC00 ----
    # When encoding with offsets 27, 30, or 31 combined with 0xFFC00:
    # - offset 27 + 0xFFC00 (FROM) with partial dates
    # - offset 30 + 0xFFC00 (SINCE) with partial dates  
    # - offset 31 + 0xFFC00 (AFTER) with partial dates
    #
    # The encoder sets:
    #   offset to 27/30/31 (saves the original 0xFFC00 part implicitly)
    #   month_1/day_1 to 0xF/0x3F when missing
    #   y2/month2/day2 to 0x3FFF/0xF/0x3F as placeholders (representing a missing second date)
    #
    # We detect this pattern, restore the original offset + 0xFFC00, and undo the month_1/day_1 modifications.
    if y2 == 0x3FFF and month2 == 0xF and day2 == 0x3F:
        is_special_offset = False
        if offset_raw == 27:
            offset = 27 + 0xFFC00
            is_special_offset = True
        elif offset_raw == 30:
            offset = 30 + 0xFFC00
            is_special_offset = True
        elif offset_raw == 31:
            offset = 31 + 0xFFC00
            is_special_offset = True
        else:
            offset = offset_raw
        
        # Undo the encoding modifications to month_1/day_1
        # The encoder set month_1=0xF and/or day_1=0x3F when the original was 0.
        # We need to reverse this based on which condition was encoded:
        if is_special_offset:
            # Reconstruct original month_1/day_1 from the encoded values
            # Case 1: month_1==0xF and day_1==0x3F → original was both 0
            if month1 == 0xF and day1 == 0x3F:
                month1 = 0
                day1 = 0
            # Case 2: month_1!=0xF and day_1==0x3F → original was month!=0 and day==0
            elif day1 == 0x3F:
                day1 = 0
            # Case 3: month_1==0xF and day_1!=0x3F → original was month==0 and day!=0
            elif month1 == 0xF:
                month1 = 0
        
        # Clear the placeholder second-date fields so decode_year_2 handles them correctly
        # Keep y2=0x3FFF so decode_year_2 recognizes it as "completely empty".
        month2 = 0
        day2 = 0
    else:
        offset = offset_raw

    struct_data = RMdate_structure()
    symbol = struct_data.get_symbol_from_offset(offset)
    struct_enum = struct_data.get_enum_from_symbol(symbol)  # not strictly needed here, but symmetric

    # ---- Decode years (undo +10000 bias and sentinels) ----

    def decode_year_1(y, m, d):
        # You used:
        #   if year_1 == 0 and ((month_1 != 0) or (day_1 != 0)):
        #       y1 = 0x3FFF
        # So if we see y1 == 0x3FFF and month/day non-zero, that means "no year, but month/day present".
        if y == 0x3FFF and (m != 0 or d != 0):
            return 0  # year_1 == 0 in RM string
        # Otherwise normal bias
        return y - 10000

    def decode_year_2(y, m, d):
        # You used:
        #   if year_2 == 0 and month_2 == 0 and day_2 == 0:
        #       y2 = 0x3FFF
        #   elif year_2 == 0 and ((month_2 != 0) or (day_2 != 0)):
        #       y2 = (0x18EF + 10000)
        #
        # So we reverse those:
        if y == 0x3FFF and m == 0 and d == 0:
            return 0  # completely empty second date
        if y == (0x18EF + 10000):
            return 0  # year_2 == 0 but month/day present
        # Otherwise normal bias
        return y - 10000

    year1 = decode_year_1(y1, month1, day1)
    year2 = decode_year_2(y2, month2, day2)

    # ---- Build RM internal date string ----
    # RM format (24 chars):
    #   0:  Type ('D','T','Q','R','.')
    #   1:  Struct symbol
    #   2:  '+' or '-' for year1
    # 3-6:  year1 (4 digits)
    # 7-8:  month1 (2 digits)
    # 9-10: day1 (2 digits)
    # 11:   '.' or '/' (we only support '.')
    # 12:   confidence1 (we'll use '+', since encoder ignores it)
    # 13:   '+' or '-' for year2
    # 14-17: year2 (4 digits)
    # 18-19: month2 (2 digits)
    # 20-21: day2 (2 digits)
    # 22:   '.' or '/' (we only support '.')
    # 23:   confidence2 (we'll use '+')

    def encode_year(y):
        sign = '+' if y >= 0 else '-'
        return sign, f"{abs(y):04d}"

    def encode_md(m, d):
        return f"{m:02d}", f"{d:02d}"

    sign1, year1_str = encode_year(year1)
    m1_str, d1_str = encode_md(month1, day1)

    sign2, year2_str = encode_year(year2)
    m2_str, d2_str = encode_md(month2, day2)

    # We cannot recover original confidence chars; encoder never used them.
    # To be symmetric with your *supported* input, we choose '+' for both.
    conf1 = '.'
    conf2 = '.'

    rm = (
        "D" +          # type
        symbol +       # struct symbol
        sign1 +
        year1_str +
        m1_str +
        d1_str +
        "." +          # no slash support
        conf2 +
        sign2 +
        year2_str +
        m2_str +
        d2_str +
        "." +          # no slash support
        conf2
    )

    return rm


# ===================================================DIV60==
class StructCode(enum.IntEnum):
    NORM = 1
    AFT = 2
    BEF = 3
    FROM = 4
    SINC = 5
    TO = 6
    UNTL = 7
    BY = 8
    OR = 9
    BTWN = 10
    FRTO = 11
    DASH = 12

# ===================================================DIV60==
class RMdate_structure:

    _data = (
        #  fmt: off
        #          0          1      2              3    4         5           6        7
        #          enum       sym    offset         num  1stShort  1stLong     2ndShort 2ndLong
        ( StructCode.NORM,    '.',   12,            1,   '',       '',         '',      ''     ),
        ( StructCode.AFT,     'A',   31 + 0xFFC00,  1,   'aft ',   'after ',   '',      ''     ),
        ( StructCode.BEF,     'B',   0,             1,   'bef ',   'before ',  '',      ''     ),
        ( StructCode.FROM,    'F',   27 + 0xFFC00,  1,   'from ',  'from ',    '',      ''     ),
        ( StructCode.SINC,    'I',   30 + 0xFFC00,  1,   'since ', 'since ',   '',      ''     ),
        ( StructCode.TO,      'T',   6,             1,   'to ',    'to ',      '',      ''     ),
        ( StructCode.UNTL,    'U',   9,             1,   'until ', 'until ',   '',      ''     ),
        ( StructCode.BY,      'Y',   3,             1,   'by ',    'by ',      '',      ''     ),
        ( StructCode.OR,      'O',   24,            2,   '',       '',         ' or ',  ' or ' ),
        ( StructCode.BTWN,    'R',   15,            2,   'bet ',   'between ', ' and ', ' and '),
        ( StructCode.FRTO,    'S',   18,            2,   'from ',  'from ',    ' to ',  ' to ' ),
        ( StructCode.DASH,    '-',   21,            2,   '',       '',         '–',     '–'    )
        # fmt: on
    )
# Sort order  TODO
# F FROM  = 1047579 = (27 + xFFC00)
# I SINCE = 1047582 = (30 + xFFC00)
# A AFTER = 1047583 = (31 + xFFC00)

    def __init__(self):
        # Build lookup dictionaries for O(1) access instead of O(n) linear search
        self._enum_lookup = {row[0]: row for row in self._data}
        self._symbol_lookup = {row[1]: row for row in self._data}
        self._offset_lookup = {row[2]: row for row in self._data}

    def get_num_from_enum(self, enum : StructCode)-> int:
        row = self._enum_lookup.get(enum)
        if row:
            return row[3]
        raise Exception(
            "Malformed RM Date: unsupported StructCode: " + str(enum))

    def get_enum_from_symbol(self, symbol : str)-> int:
        row = self._symbol_lookup.get(symbol)
        if row:
            return row[0]
        raise Exception(
            "Malformed RM Date: unsupported symbol: " + symbol)

    def get_offset_from_symbol(self, symbol : str)-> int:
        row = self._symbol_lookup.get(symbol)
        if row:
            return row[2]
        raise Exception(
            "Malformed RM Date: unsupported character: " + symbol)

    def get_symbol_from_offset(self, offset : int)-> str:
        row = self._offset_lookup.get(offset)
        if row:
            return row[1]
        raise Exception(
            "Malformed RM Date: unsupported offset: " + str(offset))

    def get_str_1(self, type, format : Format)-> str:
        row = self._enum_lookup.get(type)
        if row:
            if format == Format.SHORT:
                return row[4]
            elif format == Format.LONG:
                return row[5]
            else:
                raise Exception("Format not supported")
        raise Exception(
            "Malformed RM Date: StructCode character, no offset available")

    def get_str_2(self, type, format)-> str:
        row = self._enum_lookup.get(type)
        if row:
            if format == Format.SHORT:
                return row[6]
            elif format == Format.LONG:
                return row[7]
            else:
                raise Exception("Format not supported")
        raise Exception(
            "Malformed RM Date: StructCode character, no offset available")


 # ===================================================DIV60==
class ConfidenceCode(enum.IntEnum):
    NONE = 1
    ABT = 2
    SAY = 3
    CIR = 4
    EST = 5
    CAL = 6
    MAY = 7
    PER = 8
    APAR = 9
    LKLY = 10
    POSS = 11
    PROB = 12
    CERT = 13


# ===================================================DIV60==
class RMdate_confidence:

    _data = (
        # fmt: off
        #                0        1       2              3
        #                enum     sym     short          long
        ( ConfidenceCode.NONE,    '.',    "",            ""           ),
        ( ConfidenceCode.ABT,     'A',    "abt ",        "about "     ),
        ( ConfidenceCode.SAY,     'S',    "say ",        "say "       ),
        ( ConfidenceCode.CIR,     'C',    "ca ",         "circa "     ),
        ( ConfidenceCode.EST,     'E',    "est ",        "estimated " ),
        ( ConfidenceCode.CAL,     'L',    "calc ",       "calculated "),
        ( ConfidenceCode.MAY,     '?'   , "maybe ",      "maybe "     ),
        ( ConfidenceCode.PER,     '1',    "perhaps ",    "perhaps "   ),
        ( ConfidenceCode.APAR,    '2',    "apparently ", "apparently "),
        ( ConfidenceCode.LKLY,    '3',    "likely ",     "likely "    ),
        ( ConfidenceCode.POSS,    '4',    "poss ",       "possibly "  ),
        ( ConfidenceCode.PROB,    '5',    "prob ",       "probably "  ),
        ( ConfidenceCode.CERT,    '6',    "cert ",       "certainly " )
        # fmt: on
    )

    def __init__(self):
        # Build lookup dictionaries for O(1) access instead of O(n) linear search
        self._enum_lookup = {row[0]: row for row in self._data}
        self._symbol_lookup = {row[1]: row for row in self._data}

    def get_enum_from_symbol(self, symbol : str)-> int:
        row = self._symbol_lookup.get(symbol)
        if row:
            return row[0]
        raise Exception("Malformed RM Date: Confidence character unknown")

    def get_str(self, type, format : Format)-> str:
        row = self._enum_lookup.get(type)
        if row:
            if format == Format.SHORT:
                return row[2]
            elif format == Format.LONG:
                return row[3]
            else:
                raise Exception("Format not supported")
        raise Exception("Confidence enum not supported")


# ===================================================DIV60==
class Direction(enum.IntEnum):
    FROM_RM = 1
    TO_RM = 2


# ===================================================DIV60==
class Format(enum.IntEnum):
    SHORT = 1
    LONG = 2


# ===================================================DIV60==
# Month names lookup table - must stay in this order (index 0-13)
_MONTH_NAMES = (
    ('',   ''),
    ('Jan',  "January"),
    ('Feb',  "February"),
    ('Mar',  "March"),
    ('Apr',  "April"),
    ('May',  "May"),
    ('Jun',  "June"),
    ('Jul',  "July"),
    ('Aug',  "August"),
    ('Sep',  "September"),
    ('Oct',  "October"),
    ('Nov',  "November"),
    ('Dec',  "December"),
    ('???',  "???")
)

# Reverse lookup for month strings to numbers
_MONTH_LOOKUP = {
    'january': '01', 'jan': '01',
    'february': '02', 'feb': '02',
    'march': '03', 'mar': '03',
    'april': '04', 'apr': '04',
    'may': '05',
    'june': '06', 'jun': '06',
    'july': '07', 'jul': '07',
    'august': '08', 'aug': '08',
    'september': '09', 'sep': '09', 'sept': '09',
    'october': '10', 'oct': '10',
    'november': '11', 'nov': '11',
    'december': '12', 'dec': '12'
}

_QUARTER_MONTH_LOOKUP = {
    'march': 1, 'mar': 1,
    'june': 2, 'jun': 2,
    'september': 3, 'sep': 3, 'sept': 3,
    'december': 4, 'dec': 4
}

_QUARTER_NAMES = (
    ('', ''),
    ('March Quarter', 'Mar Qtr'),
    ('June Quarter', 'Jun Qtr'),
    ('September Quarter', 'Sep Qtr'),
    ('December Quarter', 'Dec Qtr')
)


def _quarter_month_number(date_str: str) -> Optional[int]:
    parts = date_str.strip().lower().split()
    if len(parts) < 2 or parts[1] not in {'quarter', 'qtr'}:
        return None
    return _QUARTER_MONTH_LOOKUP.get(parts[0])


def _quarter_month_str(quarter: int, style: Format) -> str:
    if quarter < 1 or quarter > 4:
        raise Exception("Quarter number out of range")
    if style == Format.LONG:
        return _QUARTER_NAMES[quarter][0]
    if style == Format.SHORT:
        return _QUARTER_NAMES[quarter][1]
    raise Exception("style not supported")


def _extract_confidence_modifier(text: str, default: str) -> tuple[str, str]:
    for _, symbol, short, long in RMdate_confidence._data:
        for prefix in (long, short):
            if prefix and text.lower().startswith(prefix.lower()):
                return text[len(prefix):].strip(), symbol
    return text, default


def _parse_quaker_number(value: str) -> int:
    for suffix in ('st', 'nd', 'rd', 'th'):
        if value.lower().endswith(suffix):
            value = value[:-2]
            break
    if not value.isdecimal():
        raise Exception(f"Invalid Quaker date number: {value}")
    return int(value)


def _parse_quaker_date(date_str: str) -> Optional[tuple]:
    date_str = date_str.strip()
    is_bc = date_str.endswith(' BC')
    if is_bc:
        date_str = date_str[:-3].strip()

    parts = date_str.split()
    lowered_parts = [part.lower() for part in parts]
    if 'mo' not in lowered_parts:
        return None

    month_index = lowered_parts.index('mo')
    if month_index == 0:
        raise Exception("Invalid Quaker date: missing month number")
    month = _parse_quaker_number(parts[month_index - 1])
    day = 0
    if month_index >= 3 and lowered_parts[month_index - 2] == 'da':
        day = _parse_quaker_number(parts[month_index - 3])
        date_prefix = parts[:month_index - 3]
    else:
        date_prefix = parts[:month_index - 1]
    if 'da' in [part.lower() for part in date_prefix]:
        raise Exception("Invalid Quaker date: malformed day")
    if month < 1 or month > 12 or day > 31:
        raise Exception("Invalid Quaker date: date field out of range")

    year = 0
    double_date = False
    remaining = parts[month_index + 1:]
    if len(remaining) > 1:
        raise Exception(f"Invalid Quaker date year: {' '.join(remaining)}")
    if remaining:
        year_text = remaining[0]
        if '/' in year_text:
            year_parts = year_text.split('/')
            if len(year_parts) != 2 or not all(part.isdecimal() for part in year_parts):
                raise Exception(f"Invalid Quaker double date year: {year_text}")
            year_text = year_parts[0]
            double_date = True
        if not year_text.isdecimal():
            raise Exception(f"Invalid Quaker date year: {year_text}")
        year = int(year_text)

    return (
        f"{year:04d}",
        f"{month:02d}",
        f"{day:02d}",
        is_bc,
        double_date
    )


def _parse_english_date(date_str: str, default_confidence: str) -> tuple[tuple, str, bool, bool]:
    date_str, confidence = _extract_confidence_modifier(date_str, default_confidence)
    quaker_date = _parse_quaker_date(date_str)
    if quaker_date is not None:
        return quaker_date, confidence, False, True
    is_quarter = _quarter_month_number(date_str) is not None
    return _parse_single_date(date_str), confidence, is_quarter, False


def _format_rmdate(
    date_type: str,
    structure: str,
    date1: tuple,
    confidence1: str,
    date2: Optional[tuple] = None,
    confidence2: str = '.'
) -> str:
    sign1 = '-' if date1[3] else '+'
    separator1 = '/' if len(date1) > 4 and date1[4] else '.'
    part1 = f"{sign1}{date1[0]}{date1[1]}{date1[2]}{separator1}{confidence1}"
    if date2 is None:
        return f"{date_type}{structure}{part1}+00000000.."

    sign2 = '-' if date2[3] else '+'
    separator2 = '/' if len(date2) > 4 and date2[4] else '.'
    part2 = f"{sign2}{date2[0]}{date2[1]}{date2[2]}{separator2}{confidence2}"
    return f"{date_type}{structure}{part1}{part2}"


# ===================================================DIV60==
def NumToMonthStr(MonthNum : int, style : Format)-> str:
    if MonthNum < 0 or MonthNum > 13:
        raise Exception("Month number out of range")
    if style == Format.LONG:
        index=1
    elif style == Format.SHORT:
        index=0
    else:
        raise Exception("style not supported")

    return _MONTH_NAMES[MonthNum][index]


# ===================================================DIV60==
def RMDate_str_TO_English_str(rmdate: str) -> str:
    """Convert RMDate string to English string using LONG format.
    
    This is a wrapper around RMDate_str_TO_en_str that uses Format.LONG
    as the default format for user-readable output.
    
    Args:
        rmdate: RMDate string in internal RM format (e.g., 'D.+20250216..+00000000..')
    
    Returns:
        English human-readable date string (e.g., '10 Jan 1959')
        
    Raises:
        Exception: If rmdate format is invalid or unsupported
    """
    return RMDate_str_TO_en_str(rmdate, Format.LONG)


def en_str_TO_RMDate_str(english: str) -> str:
    """Convert English date string back to RMDate format.
    
    Parses an English human-readable date string and converts it back to
    the internal RMDate format used by RootsMagic.
    
    Args:
        english: English human-readable date string
        
    Returns:
        RMDate string in internal RM format (24 characters)
        
    Raises:
        Exception: If the date string cannot be parsed
    """
    if english == "":
        return "."

    english, confidence_symbol = _extract_confidence_modifier(english.strip(), '.')
    struct_symbol = '.'

    structure_map = {
        'after ': 'A',
        'before ': 'B',
        'from ': 'F',
        'since ': 'I',
        'to ': 'T',
        'until ': 'U',
        'by ': 'Y',
        'between ': 'R'
    }

    for struct_text, struct_sym in structure_map.items():
        if english.startswith(struct_text):
            struct_symbol = struct_sym
            english = english[len(struct_text):].strip()
            break

    if english.find(' to ') > 0 and struct_symbol == 'F':
        to_pos = english.find(' to ')
        date1_str = english[:to_pos].strip()
        date2_str = english[to_pos + 4:].strip()
        date1, confidence1, quarter1, quaker1 = _parse_english_date(date1_str, confidence_symbol)
        date2, confidence2, quarter2, quaker2 = _parse_english_date(date2_str, confidence_symbol)
        return _format_rmdate(
            'Q' if quaker1 or quaker2 else 'R' if quarter1 or quarter2 else 'D',
            'S',
            date1,
            confidence1,
            date2,
            confidence2
        )

    if ' or ' in english and struct_symbol == '.':
        or_pos = english.find(' or ')
        date1_str = english[:or_pos].strip()
        date2_str = english[or_pos + 4:].strip()
        date1, confidence1, quarter1, quaker1 = _parse_english_date(date1_str, confidence_symbol)
        date2, confidence2, quarter2, quaker2 = _parse_english_date(date2_str, confidence_symbol)
        return _format_rmdate(
            'Q' if quaker1 or quaker2 else 'R' if quarter1 or quarter2 else 'D',
            'O',
            date1,
            confidence1,
            date2,
            confidence2
        )

    if struct_symbol == 'R':
        and_pos = english.find(' and ')
        if and_pos == -1:
            raise Exception(f"Invalid between date format: {english}")

        date1_str = english[:and_pos].strip()
        date2_str = english[and_pos + 5:].strip()
        date1, confidence1, quarter1, quaker1 = _parse_english_date(date1_str, confidence_symbol)
        date2, confidence2, quarter2, quaker2 = _parse_english_date(date2_str, confidence_symbol)
        return _format_rmdate(
            'Q' if quaker1 or quaker2 else 'R' if quarter1 or quarter2 else 'D',
            'R',
            date1,
            confidence1,
            date2,
            confidence2
        )

    if '–' in english and struct_symbol == '.':
        parts = english.split('–')
        if len(parts) != 2:
            raise Exception(f"Invalid dash date format: {english}")

        date1, confidence1, quarter1, quaker1 = _parse_english_date(parts[0].strip(), confidence_symbol)
        date2, confidence2, quarter2, quaker2 = _parse_english_date(parts[1].strip(), confidence_symbol)
        return _format_rmdate(
            'Q' if quaker1 or quaker2 else 'R' if quarter1 or quarter2 else 'D',
            '-',
            date1,
            confidence1,
            date2,
            confidence2
        )

    date1, confidence1, is_quarter, is_quaker = _parse_english_date(english, confidence_symbol)
    return _format_rmdate(
        'Q' if is_quaker else 'R' if is_quarter else 'D',
        struct_symbol,
        date1,
        confidence1
    )


def _parse_single_date(date_str: str) -> tuple:
    """Parse a single English date string into (year_padded, month_padded, day_padded, is_bc).
    
    Handles patterns like:
    - "13 January 1921" -> ("1921", "01", "13", False)
    - "13 ??? 1921" -> ("1921", "00", "13", False) - missing month
    - "1921" -> ("1921", "00", "00", False) - year only
    - "13 ???" -> ("0000", "00", "13", False) - day only
    - "1 January 10 BC" -> ("0010", "01", "01", True)
    """
    date_str = date_str.strip()
    
    if date_str == "":
        return ("0000", "00", "00", False)
    
    # Remove BC suffix
    is_bc = False
    if date_str.endswith(' BC'):
        is_bc = True
        date_str = date_str[:-3].strip()

    quarter = _quarter_month_number(date_str)
    if quarter is not None:
        year = "0000"
        for part in date_str.split()[2:]:
            try:
                num = int(part)
                if num > 0:
                    year = str(num).zfill(4)
            except ValueError:
                pass
        return (year, f"{quarter:02d}", "00", is_bc)
    
    # Split by spaces
    parts = date_str.split()
    
    year = "0000"
    month = "00"
    day = "00"
    
    # Find month first to understand structure
    month_index = -1
    has_missing_month = False
    for i, part in enumerate(parts):
        part_lower = part.lower()
        if part_lower in _MONTH_LOOKUP:
            month = _MONTH_LOOKUP[part_lower]
            month_index = i
            break
        elif part == '???':
            # ??? is a placeholder for missing month
            has_missing_month = True
            month_index = i
            month = "00"
            break
    
    # Parse based on month position
    if month_index >= 0:
        # We found a month (or ???), so parse relative to it
        # Pattern: [DAY] MONTH/??? YEAR
        for i, part in enumerate(parts):
            if i == month_index:
                continue  # Skip the month itself or the ???
            
            try:
                num = int(part)
                if num < 0:
                    continue
                
                if i < month_index:
                    # Number before month: should be day (1-31)
                    if 1 <= num <= 31:
                        day = str(num).zfill(2)
                else:
                    # Number after month: should be year
                    year = str(num).zfill(4)
            except ValueError:
                # Not a number, skip
                pass
    else:
        # No month found, all numbers should be treated as years
        for part in parts:
            try:
                num = int(part)
                if num < 0:
                    continue
                if num > 0:
                    year = str(num).zfill(4)
            except ValueError:
                # Not a number, skip
                pass
    
    return (year, month, day, is_bc)

# ===================================================DIV60==
