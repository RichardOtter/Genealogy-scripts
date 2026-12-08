#!/usr/bin/env python3
"""
Launcher script to run RMDate test suite.
Can be run directly or imported as a module.
Saves results to rmdate_test_results.txt in the testing folder.
"""

import subprocess
import sys
from pathlib import Path

def run_tests():
    """Run the RMDate test suite and save results to rmdate_test_results.txt."""
    # Script is in the testing folder, so test_dir is the same as script's directory
    test_dir = Path(__file__).resolve().parent
    sys.path.insert(0, str(test_dir))
    
    # Save results to rmdate_test_results.txt in the testing folder
    results_file = test_dir / "rmdate_test_results.txt"
    
    with open(results_file, "w", encoding="utf-8") as f:
        result = subprocess.run(
            [sys.executable, "-m", "unittest", "test_rmdate", "-v"],
            cwd=test_dir,
            stdout=f,
            stderr=subprocess.STDOUT
        )
    
    print(f"Test results saved to: {results_file}")
    return result.returncode

if __name__ == "__main__":
    sys.exit(run_tests())
