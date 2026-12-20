import os
from dotenv import dotenv_values
pytest_plugins=['app.pytest_security']

# Private local environment; missing or unsafe TEST_DATABASE_URL is fatal.
for key,value in dotenv_values('.env').items():
    if key in ('DATABASE_URL','TEST_DATABASE_URL','TEST_DATABASE_ALLOWED_PORT') and value is not None:
        os.environ.setdefault(key,value)
