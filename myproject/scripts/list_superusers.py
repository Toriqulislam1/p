import os
import sys

# ensure project root is on path
sys.path.append(os.path.dirname(os.path.dirname(__file__)))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'myproject.settings')

import django
from django.core.exceptions import ImproperlyConfigured

try:
    django.setup()
except ImproperlyConfigured as e:
    print('Django improperly configured:', e)
    sys.exit(1)

from django.contrib.auth import get_user_model
User = get_user_model()

superusers = list(User.objects.filter(is_superuser=True).values('username', 'email'))
if not superusers:
    print('NO_SUPERUSERS')
else:
    for u in superusers:
        print(f"USERNAME:{u['username']} EMAIL:{u['email']}")
