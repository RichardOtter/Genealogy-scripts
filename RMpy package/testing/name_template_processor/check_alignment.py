"""
Check alignment of test names and docstrings
"""
import re
import sys
from pathlib import Path

test_file = Path(__file__).resolve().parent / "test_name_template_processor.py"

with open(test_file, 'r') as f:
    content = f.read()

# Find all test methods
pattern = r'def (test_\w+)\(self\):\s*"""(.+?)"""'
matches = re.findall(pattern, content, re.DOTALL)

print("TEST NAME vs DOCSTRING ALIGNMENT\n")
print("=" * 100)

issues = []
for test_name, docstring in matches:
    # Clean up docstring
    doc_lines = [line.strip() for line in docstring.split('\n') if line.strip()]
    first_line = doc_lines[0] if doc_lines else ""
    
    # Check if name and docstring are aligned
    # Convert test_name to readable format
    readable_name = test_name.replace('_', ' ').title()
    
    # Check for obvious misalignment
    is_misaligned = False
    issues_list = []
    
    # Check 1: Does docstring actually describe the test?
    if not first_line:
        is_misaligned = True
        issues_list.append("Missing docstring")
    
    # Check 2: Obvious naming mismatches
    if "test_none" in test_name and "none" not in first_line.lower() and "None" not in first_line:
        if "empty" in first_line.lower() or "blank" in first_line.lower():
            is_misaligned = True
            issues_list.append("Name says 'none' but docstring says 'empty/blank'")
    
    if "test_empty" in test_name and "empty" not in first_line.lower() and "None" in first_line:
        is_misaligned = True
        issues_list.append("Name says 'empty' but docstring says 'None'")
    
    if is_misaligned or issues_list:
        print(f"⚠️  {test_name}")
        print(f"    Doc: \"{first_line}\"")
        for issue in issues_list:
            print(f"    Issue: {issue}")
        print()
        issues.append((test_name, first_line, issues_list))

if not issues:
    print("✅ All tests have aligned names and docstrings!")
else:
    print(f"\n{len(issues)} potential alignment issues found")
    sys.exit(1)
