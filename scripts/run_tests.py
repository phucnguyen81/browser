from pathlib import Path
import unittest


if __name__ == "__main__":
    unittest.main(
        module=None,
        argv=[
            "run_tests.py",
            "discover",
            "-s",
            str(Path(__file__).resolve().parent),
            "-p",
            "*_test.py",
        ],
    )
