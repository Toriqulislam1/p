import os
import django
from django.db import connection, utils

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'myproject.settings')
django.setup()

with connection.cursor() as cur:
    try:
        cur.execute("SELECT 1 FROM business_businesssettings LIMIT 1")
        print('TABLE_EXISTS')
    except utils.OperationalError:
        cur.execute('''
            CREATE TABLE business_businesssettings (
                id integer PRIMARY KEY AUTOINCREMENT,
                company_name varchar(200),
                email varchar(254),
                phone varchar(50),
                logo varchar(100),
                favicon varchar(100),
                updated_at datetime
            );
        ''')
        connection.commit()
        print('TABLE_CREATED')

# try to insert a default row if none
from myproject.business.models import BusinessSettings
if BusinessSettings.objects.count() == 0:
    BusinessSettings.objects.create(company_name='Your Company', email='', phone='')
    print('DEFAULT_ROW_CREATED')
else:
    print('ROW_EXISTS')
