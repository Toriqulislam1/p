import sqlite3
p='d:/laragon/www/p/myproject/db.sqlite3'
conn=sqlite3.connect(p)
cur=conn.cursor()
try:
    cur.execute("SELECT app,name,applied FROM django_migrations ORDER BY applied DESC LIMIT 50")
    rows=cur.fetchall()
    for r in rows:
        print(r)
except Exception as e:
    print('ERR',e)
finally:
    conn.close()
