import sys
import os

# Add the backend directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__)))

# Add venv site-packages
venv_site = os.path.join(os.path.dirname(__file__), '.venv', 'Lib', 'site-packages')
if os.path.isdir(venv_site):
    sys.path.insert(0, venv_site)

import pytest
import os

# Change to backend directory for test discovery
os.chdir(os.path.join(os.path.dirname(__file__)))

# Run the tests
exit_code = pytest.main(['-v', 'tests\test_chat_schemas.py'])
sys.exit(exit_code)
