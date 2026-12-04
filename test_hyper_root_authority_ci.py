"""Discover the new offline lab delta from the existing root unit-test job."""
from pathlib import Path
import subprocess
import sys
import unittest

class TestHyperRootAuthorityCI(unittest.TestCase):
    def test_targeted_authority_delta(self):
        lab=Path(__file__).resolve().parent/'lab'/'quality009'
        self.assertTrue((lab/'test_root_cause_authority_delta.py').is_file())
        subprocess.run([sys.executable,'-m','unittest','-v','test_root_cause_authority_delta.py'],cwd=lab,check=True,timeout=30)
