"""Discover the offline A07 segmented snapshot candidate in existing CI."""
from pathlib import Path
import subprocess
import sys
import unittest

class TestHyperStateSegmentedBackupCI(unittest.TestCase):
    def test_targeted_segmented_state_backup(self):
        root=Path(__file__).resolve().parent
        lab=root/'lab'/'foundation'
        self.assertTrue((lab/'test_state_segmented_backup_lab.py').is_file())
        subprocess.run([sys.executable,'-m','unittest','-v','test_state_segmented_backup_lab.py'],cwd=lab,
                       env={'PYTHONPATH':str(root),'PYTHONDONTWRITEBYTECODE':'1'},check=True,timeout=60)
