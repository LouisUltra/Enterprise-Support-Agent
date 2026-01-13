#!/usr/bin/env python3
"""
Scan for sensitive information in the codebase.

This script searches for SMPA-specific terms and other sensitive information
that should not be included in the open-source release.
"""

import os
import re
from pathlib import Path
from typing import List, Tuple

# Sensitive patterns to search for
SENSITIVE_PATTERNS = [
    (r'SMPA', 'SMPA reference'),
    (r'smpa', 'smpa reference (lowercase)'),
    (r'shanghaimedical', 'Shanghai Medical reference'),
    (r'上海市医药采购', 'Shanghai Medical Procurement (Chinese)'),
    (r'上海医药', 'Shanghai Medical (Chinese)'),
    (r'医保', 'Medical Insurance (Chinese)'),
    (r'31773240', 'Phone number'),
    (r'smpaa\.cn', 'SMPA domain'),
]

# Directories to exclude from scanning
EXCLUDE_DIRS = {
    '.git',
    '.venv',
    'venv',
    '__pycache__',
    '.pytest_cache',
    'node_modules',
    '.kiro',
    'dist',
    'build',
    '*.egg-info',
}

# Files to exclude
EXCLUDE_FILES = {
    'scan_sensitive_data.py',  # This script itself
    'REFACTORING_LOG.md',  # Refactoring log (deleted)
    'SMPA_PEOJECT_SUMMARY.md',  # Project summary (deleted)
    'MIGRATION.md',  # Old migration guide (deleted)
    'MIGRATION_FROM_OTHER_SYSTEMS.md',  # Generic migration guide (safe)
}

# File extensions to scan
SCAN_EXTENSIONS = {
    '.py', '.md', '.txt', '.yml', '.yaml', '.json', 
    '.toml', '.cfg', '.ini', '.sh', '.env.example'
}


def should_scan_file(file_path: Path) -> bool:
    """Check if file should be scanned."""
    # Check if in excluded directory
    for exclude_dir in EXCLUDE_DIRS:
        if exclude_dir in file_path.parts:
            return False
    
    # Check if excluded file
    if file_path.name in EXCLUDE_FILES:
        return False
    
    # Check extension
    if file_path.suffix not in SCAN_EXTENSIONS:
        return False
    
    return True


def scan_file(file_path: Path) -> List[Tuple[int, str, str]]:
    """
    Scan a file for sensitive patterns.
    
    Returns:
        List of (line_number, pattern_name, line_content) tuples
    """
    matches = []
    
    try:
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            for line_num, line in enumerate(f, 1):
                for pattern, pattern_name in SENSITIVE_PATTERNS:
                    if re.search(pattern, line, re.IGNORECASE):
                        matches.append((line_num, pattern_name, line.strip()))
    except Exception as e:
        print(f"Error reading {file_path}: {e}")
    
    return matches


def scan_directory(root_dir: Path) -> dict:
    """
    Scan directory recursively for sensitive information.
    
    Returns:
        Dictionary mapping file paths to list of matches
    """
    results = {}
    
    for file_path in root_dir.rglob('*'):
        if file_path.is_file() and should_scan_file(file_path):
            matches = scan_file(file_path)
            if matches:
                results[file_path] = matches
    
    return results


def print_results(results: dict):
    """Print scan results in a readable format."""
    if not results:
        print("✅ No sensitive information found!")
        return
    
    print(f"⚠️  Found sensitive information in {len(results)} file(s):\n")
    
    for file_path, matches in sorted(results.items()):
        print(f"📄 {file_path}")
        for line_num, pattern_name, line_content in matches:
            print(f"   Line {line_num}: [{pattern_name}]")
            print(f"   > {line_content[:100]}...")
        print()


def generate_report(results: dict, output_file: Path):
    """Generate a detailed report file."""
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write("# Sensitive Information Scan Report\n\n")
        f.write(f"Total files with matches: {len(results)}\n\n")
        
        if not results:
            f.write("✅ No sensitive information found!\n")
            return
        
        for file_path, matches in sorted(results.items()):
            f.write(f"## {file_path}\n\n")
            for line_num, pattern_name, line_content in matches:
                f.write(f"- Line {line_num}: [{pattern_name}]\n")
                f.write(f"  ```\n  {line_content}\n  ```\n\n")


def main():
    """Main function."""
    print("🔍 Scanning for sensitive information...\n")
    
    # Get project root
    script_dir = Path(__file__).parent
    project_root = script_dir.parent
    
    # Scan directory
    results = scan_directory(project_root)
    
    # Print results
    print_results(results)
    
    # Generate report
    report_file = project_root / 'sensitive_data_scan_report.txt'
    generate_report(results, report_file)
    print(f"📝 Detailed report saved to: {report_file}")
    
    # Exit with error code if sensitive data found
    if results:
        print("\n❌ Please review and remove sensitive information before open-sourcing.")
        return 1
    else:
        print("\n✅ All clear! Project is ready for open-source release.")
        return 0


if __name__ == '__main__':
    exit(main())
