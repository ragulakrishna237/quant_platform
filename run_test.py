import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))
from tests.integration.test_engine import test_engine_runs_dummy_strategy

if __name__ == "__main__":
    test_engine_runs_dummy_strategy()
    print("Test passed!")
