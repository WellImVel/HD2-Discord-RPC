"""Запуск всех тестов: python run_tests.py"""
import os
import sys
import unittest

here = os.path.dirname(os.path.abspath(__file__))
tests = os.path.join(here, "tests")
sys.path[:0] = [here, tests]
suite = unittest.defaultTestLoader.discover(tests, pattern="test_*.py", top_level_dir=tests)
result = unittest.TextTestRunner(verbosity=1).run(suite)
sys.exit(0 if result.wasSuccessful() else 1)
