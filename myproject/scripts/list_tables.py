import sqlite3
p='d:/laragon/www/p/myproject/db.sqlite3'
conn=sqlite3.connect(p)
cur=conn.cursor()
cur.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name;")
print('\n'.join([r[0] for r in cur.fetchall()]))
conn.close()
