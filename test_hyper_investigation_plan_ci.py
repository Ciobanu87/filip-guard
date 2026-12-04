"""Discover the new offline planner delta from the existing root unit-test job."""
from pathlib import Path
import subprocess
import sys
import unittest

class TestHyperInvestigationPlanCI(unittest.TestCase):
    def test_targeted_investigation_plan(self):
        lab=Path(__file__).resolve().parent/'lab'/'quality009'
        self.assertTrue((lab/'test_investigation_plan_lab.py').is_file())
        subprocess.run([sys.executable,'-m','unittest','-v','test_investigation_plan_lab.py'],cwd=lab,check=True,timeout=30)
