import sqlite3
import datetime
p='d:/laragon/www/p/myproject/db.sqlite3'
conn=sqlite3.connect(p)
cur=conn.cursor()
# create table
cur.execute('''
CREATE TABLE IF NOT EXISTS business_businesssettings (
    id integer PRIMARY KEY AUTOINCREMENT,
    company_name varchar(200) NULL,
    email varchar(254) NULL,
    phone varchar(50) NULL,
    logo varchar(100) NULL,
    favicon varchar(100) NULL,
    updated_at datetime NULL
);
''')
# ensure django_migrations exists
cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='django_migrations'")
if cur.fetchone():
    # check if migration recorded
    cur.execute("SELECT 1 FROM django_migrations WHERE app='business' AND name='0001_initial'")
    if not cur.fetchone():
        cur.execute("INSERT INTO django_migrations (app, name, applied) VALUES (?, ?, ?)",
                    ('business','0001_initial', datetime.datetime.utcnow().isoformat()))
        print('INSERTED_MIGRATION')
    else:
        print('MIGRATION_PRESENT')
else:
    print('NO_DJANGO_MIGRATIONS_TABLE')
conn.commit()
conn.close()
print('TABLE_OK')
