""" shared test helpers """
import os
import sys

ADDON = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ADDON not in sys.path:
  sys.path.insert(0, ADDON)
FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fixtures')
