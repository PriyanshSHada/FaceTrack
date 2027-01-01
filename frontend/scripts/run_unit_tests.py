import sys
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))


def main():
    suite = unittest.TestSuite()
    loader = unittest.TestLoader()
    for module_name in (
        "tests.test_case_csv_export",
        "tests.test_local_storage",
        "tests.test_worker_recovery",
        "tests.test_face_engine_setup",
        "tests.test_worker_matches",
    ):
        suite.addTests(loader.loadTestsFromName(module_name))

    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
