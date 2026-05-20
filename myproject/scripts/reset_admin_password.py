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
    print('DJANGO_CONFIG_ERROR:', e)
    sys.exit(1)

from django.contrib.auth import get_user_model
User = get_user_model()

# password from env var or first arg
password = os.environ.get('NEW_PASS') or (sys.argv[1] if len(sys.argv) > 1 else None)
if not password:
    print('NO_PASSWORD')
    sys.exit(2)

username = os.environ.get('TARGET_USER') or (sys.argv[2] if len(sys.argv) > 2 else 'admin')

try:
    user = User.objects.get(username=username)
except User.DoesNotExist:
    print('NO_USER')
    sys.exit(3)

user.set_password(password)
user.save()
print('PASSWORD_SET')
