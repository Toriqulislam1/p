import os
import sys

sys.path.append(os.path.dirname(os.path.dirname(__file__)))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'myproject.settings')

import django
from django.core.management import call_command

django.setup()

try:
    call_command('migrate', 'myproject.business', verbosity=1)
    print('MIGRATE_OK')
except Exception as e:
    print('MIGRATE_ERROR', e)
    raise
