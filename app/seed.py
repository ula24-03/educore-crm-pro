import getpass
import os
import sqlite3
from app.main import create_app, ph

def seed():
    path=os.getenv('EDUCORE_DB','educore.db')
    create_app(path)
    with sqlite3.connect(path) as c:
        for role in ('admin','teacher','accountant'):
            if c.execute('SELECT id FROM users WHERE username=?',(role,)).fetchone(): continue
            password=getpass.getpass(f'Choose password for {role} (min 10 chars): ')
            if len(password)<10: raise SystemExit('Password too short')
            c.execute('INSERT INTO users(username,password,role) VALUES(?,?,?)',(role,ph.hash(password),role))
    print('Accounts ready. No passwords stored in source code.')
if __name__=='__main__': seed()
