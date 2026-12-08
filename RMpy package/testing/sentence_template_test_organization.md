"""
Tests for the Sentence Template Language Processor
Organized by feature progression
"""

# ORGANIZATION:
# 
# 1. FOUNDATIONS (Field substitution)
#    - TestBasicFieldSubstitution (10 tests)
#    
# 2. CORE FIELD VALUE FEATURES
#    - TestNoneValues (11 tests) - moved up: missing data handling
#    - TestCapitalizationOptions (9 tests) - field formatting
#    - TestDataTypes (4 tests) - field type handling
#    
# 3. LANGUAGE FEATURES (Switches)
#    - TestSimpleSwitches (8 tests) - basic conditionals
#    - TestValueSwitches (5 tests) - value-based conditionals
#    - TestNestedSwitches (3 tests) - advanced nesting
#    
# 4. MARKUP FEATURES
#    - TestFormattingTags (5 tests) - HTML-like tags
#    - TestEscapeCharacters (5 tests) - escape sequences
#    
# 5. VALIDATION & ROBUSTNESS
#    - TestEmptyAndNullInputs (4 tests) - input validation
#    - TestEdgeCases (5 tests) - edge cases/error conditions
#    
# 6. INTEGRATION TESTS
#    - TestComplexRealWorldExamples (5 tests) - real-world scenarios
#
# TOTAL: 74 tests
