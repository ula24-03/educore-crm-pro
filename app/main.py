from datetime import date
import hashlib
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent
SCHEMA = '''
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, password TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('admin','teacher','accountant')));
CREATE TABLE IF NOT EXISTS tokens(digest TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS students(id INTEGER PRIMARY KEY, name TEXT NOT NULL, phone TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','inactive')));
CREATE TABLE IF NOT EXISTS courses(id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, price INTEGER NOT NULL CHECK(price>=0));
CREATE TABLE IF NOT EXISTS groups(id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, course_id INTEGER NOT NULL REFERENCES courses(id), teacher_id INTEGER NOT NULL REFERENCES users(id), capacity INTEGER NOT NULL CHECK(capacity>0));
CREATE TABLE IF NOT EXISTS enrollments(id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES students(id), group_id INTEGER NOT NULL REFERENCES groups(id), UNIQUE(student_id,group_id));
CREATE TABLE IF NOT EXISTS attendance(id INTEGER PRIMARY KEY, enrollment_id INTEGER NOT NULL REFERENCES enrollments(id), day TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('present','absent','late','excused')), UNIQUE(enrollment_id,day));
CREATE TABLE IF NOT EXISTS invoices(id INTEGER PRIMARY KEY, enrollment_id INTEGER NOT NULL REFERENCES enrollments(id), amount INTEGER NOT NULL CHECK(amount>0), period TEXT NOT NULL, UNIQUE(enrollment_id,period));
CREATE TABLE IF NOT EXISTS payments(id INTEGER PRIMARY KEY, invoice_id INTEGER NOT NULL REFERENCES invoices(id), amount INTEGER NOT NULL CHECK(amount>0), receipt TEXT UNIQUE NOT NULL);
'''
ph = PasswordHasher()

class Login(BaseModel):
    username: str = Field(min_length=1,max_length=80)
    password: str = Field(min_length=1,max_length=200)
class Student(BaseModel):
    name: str = Field(min_length=1,max_length=150,pattern=r'.*\S.*')
    phone: str = Field(default='',max_length=30)
    status: Literal['active','inactive']='active'
class Course(BaseModel):
    name: str = Field(min_length=1,max_length=150)
    price: int = Field(ge=0,le=10**12)
class Group(BaseModel):
    name: str = Field(min_length=1,max_length=100)
    course_id: int
    teacher_id: int
    capacity: int = Field(ge=1,le=500)
class Enrollment(BaseModel):
    student_id: int
    group_id: int
class Attendance(BaseModel):
    enrollment_id: int
    day: date
    status: Literal['present','absent','late','excused']
class Invoice(BaseModel):
    enrollment_id: int
    amount: int = Field(gt=0,le=10**12)
    period: str = Field(pattern=r'^\d{4}-(0[1-9]|1[0-2])$')
class Payment(BaseModel):
    invoice_id: int
    amount: int = Field(gt=0,le=10**12)
    receipt: str = Field(min_length=1,max_length=100)

def create_app(db_path=None):
    path = str(db_path or os.getenv('EDUCORE_DB','educore.db'))
    @contextmanager
    def db():
        con=sqlite3.connect(path,timeout=10)
        con.row_factory=sqlite3.Row
        con.execute('PRAGMA foreign_keys=ON')
        try:
            yield con
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()
    with db() as c:
        c.executescript(SCHEMA)
    app=FastAPI(title='EduCore CRM',version='0.1.0')
    app.mount('/static',StaticFiles(directory=ROOT/'static'),name='static')
    def digest(token): return hashlib.sha256(token.encode()).hexdigest()
    def auth(authorization: str=Header(default='')):
        if not authorization.startswith('Bearer '): raise HTTPException(401,'Login required')
        with db() as c:
            row=c.execute('SELECT users.id,username,role FROM tokens JOIN users ON users.id=tokens.user_id WHERE digest=? AND expires>?',(digest(authorization[7:]),int(time.time()))).fetchone()
        if not row: raise HTTPException(401,'Invalid or expired session')
        return dict(row)
    def roles(*allowed):
        def check(user=Depends(auth)):
            if user['role'] not in allowed: raise HTTPException(403,'Forbidden')
            return user
        return check
    admin=roles('admin'); finance=roles('admin','accountant'); teaching=roles('admin','teacher')
    def rows(sql,args=()):
        with db() as c: return [dict(r) for r in c.execute(sql,args)]
    def insert(table,data):
        keys=list(data)
        try:
            with db() as c:
                cur=c.execute(f'INSERT INTO {table} ({",".join(keys)}) VALUES ({",".join("?" for _ in keys)})',list(data.values()))
                return {'id':cur.lastrowid,**data}
        except sqlite3.IntegrityError: raise HTTPException(409,'Conflicting or invalid reference')
    @app.get('/')
    def index(): return FileResponse(ROOT/'static/index.html')
    @app.get('/health')
    def health(): return {'status':'ok'}
    @app.post('/api/v1/login')
    def login(body:Login):
        with db() as c:
            u=c.execute('SELECT * FROM users WHERE username=?',(body.username,)).fetchone()
            try: valid=bool(u and ph.verify(u['password'],body.password))
            except VerificationError: valid=False
            if not valid: raise HTTPException(401,'Invalid credentials')
            token=secrets.token_urlsafe(32)
            c.execute('DELETE FROM tokens WHERE expires<=?',(int(time.time()),))
            c.execute('INSERT INTO tokens VALUES(?,?,?)',(digest(token),u['id'],int(time.time())+3600))
            return {'token':token,'role':u['role'],'username':u['username']}
    @app.post('/api/v1/logout')
    def logout(authorization:str=Header(default=''),user=Depends(auth)):
        with db() as c: c.execute('DELETE FROM tokens WHERE digest=?',(digest(authorization[7:]),))
        return {'ok':True}
    @app.get('/api/v1/students')
    def students(q:str='',limit:int=Query(100,ge=1,le=100),offset:int=Query(0,ge=0),u=Depends(auth)):
        if u['role']=='teacher': return rows('SELECT DISTINCT s.* FROM students s JOIN enrollments e ON e.student_id=s.id JOIN groups g ON g.id=e.group_id WHERE g.teacher_id=? AND s.name LIKE ? ORDER BY s.id LIMIT ? OFFSET ?',(u['id'],'%'+q+'%',limit,offset))
        return rows('SELECT * FROM students WHERE name LIKE ? ORDER BY id LIMIT ? OFFSET ?',('%'+q+'%',limit,offset))
    @app.post('/api/v1/students',status_code=201)
    def student_add(body:Student,u=Depends(admin)): return insert('students',body.model_dump())
    @app.put('/api/v1/students/{id}')
    def student_edit(id:int,body:Student,u=Depends(admin)):
        with db() as c:
            if not c.execute('UPDATE students SET name=?,phone=?,status=? WHERE id=?',(body.name,body.phone,body.status,id)).rowcount: raise HTTPException(404,'Not found')
        return {'id':id,**body.model_dump()}
    @app.delete('/api/v1/students/{id}')
    def student_delete(id:int,u=Depends(admin)):
        try:
            with db() as c:
                if not c.execute('DELETE FROM students WHERE id=?',(id,)).rowcount: raise HTTPException(404,'Not found')
        except sqlite3.IntegrityError: raise HTTPException(409,'Student has enrollments; archive instead')
        return {'ok':True}
    @app.get('/api/v1/teachers')
    def teachers(u=Depends(admin)): return rows("SELECT id,username FROM users WHERE role='teacher'")
    @app.get('/api/v1/courses')
    def courses(u=Depends(auth)): return rows('SELECT * FROM courses ORDER BY id')
    @app.post('/api/v1/courses',status_code=201)
    def course_add(body:Course,u=Depends(admin)): return insert('courses',body.model_dump())
    @app.get('/api/v1/groups')
    def groups(u=Depends(auth)):
        return rows('SELECT * FROM groups WHERE teacher_id=?',(u['id'],)) if u['role']=='teacher' else rows('SELECT * FROM groups')
    @app.post('/api/v1/groups',status_code=201)
    def group_add(body:Group,u=Depends(admin)):
        if not rows("SELECT id FROM users WHERE id=? AND role='teacher'",(body.teacher_id,)): raise HTTPException(422,'Teacher required')
        return insert('groups',body.model_dump())
    @app.put('/api/v1/courses/{id}')
    def course_edit(id:int,body:Course,u=Depends(admin)):
        try:
            with db() as c:
                if not c.execute('UPDATE courses SET name=?,price=? WHERE id=?',(body.name,body.price,id)).rowcount: raise HTTPException(404,'Not found')
        except sqlite3.IntegrityError: raise HTTPException(409,'Course name already exists')
        return {'id':id,**body.model_dump()}
    @app.delete('/api/v1/courses/{id}')
    def course_delete(id:int,u=Depends(admin)):
        try:
            with db() as c:
                if not c.execute('DELETE FROM courses WHERE id=?',(id,)).rowcount: raise HTTPException(404,'Not found')
        except sqlite3.IntegrityError: raise HTTPException(409,'Course has groups')
        return {'ok':True}
    @app.put('/api/v1/groups/{id}')
    def group_edit(id:int,body:Group,u=Depends(admin)):
        try:
            with db() as c:
                c.execute('BEGIN IMMEDIATE')
                if not c.execute("SELECT id FROM users WHERE id=? AND role='teacher'",(body.teacher_id,)).fetchone(): raise HTTPException(422,'Teacher required')
                if c.execute('SELECT COUNT(*) FROM enrollments WHERE group_id=?',(id,)).fetchone()[0]>body.capacity: raise HTTPException(409,'Capacity below current enrollment')
                if not c.execute('UPDATE groups SET name=?,course_id=?,teacher_id=?,capacity=? WHERE id=?',(body.name,body.course_id,body.teacher_id,body.capacity,id)).rowcount: raise HTTPException(404,'Not found')
        except sqlite3.IntegrityError: raise HTTPException(409,'Conflicting or invalid reference')
        return {'id':id,**body.model_dump()}
    @app.delete('/api/v1/groups/{id}')
    def group_delete(id:int,u=Depends(admin)):
        try:
            with db() as c:
                if not c.execute('DELETE FROM groups WHERE id=?',(id,)).rowcount: raise HTTPException(404,'Not found')
        except sqlite3.IntegrityError: raise HTTPException(409,'Group has enrollments')
        return {'ok':True}
    @app.get('/api/v1/enrollments')
    def enrollments(u=Depends(auth)):
        sql='SELECT e.*,s.name AS student,g.name AS group_name FROM enrollments e JOIN students s ON s.id=e.student_id JOIN groups g ON g.id=e.group_id'
        return rows(sql+' WHERE g.teacher_id=?',(u['id'],)) if u['role']=='teacher' else rows(sql)
    @app.post('/api/v1/enrollments',status_code=201)
    def enroll(body:Enrollment,u=Depends(admin)):
        try:
            with db() as c:
                c.execute('BEGIN IMMEDIATE')
                g=c.execute('SELECT capacity FROM groups WHERE id=?',(body.group_id,)).fetchone()
                if not g: raise HTTPException(404,'Group not found')
                if c.execute('SELECT COUNT(*) FROM enrollments WHERE group_id=?',(body.group_id,)).fetchone()[0]>=g[0]: raise HTTPException(409,'Group full')
                cur=c.execute('INSERT INTO enrollments(student_id,group_id) VALUES (?,?)',(body.student_id,body.group_id))
                return {'id':cur.lastrowid}
        except sqlite3.IntegrityError: raise HTTPException(409,'Duplicate or invalid enrollment')
    @app.get('/api/v1/attendance')
    def attendance(u=Depends(teaching)):
        sql='SELECT a.*,s.name AS student FROM attendance a JOIN enrollments e ON e.id=a.enrollment_id JOIN students s ON s.id=e.student_id JOIN groups g ON g.id=e.group_id'
        return rows(sql+' WHERE g.teacher_id=?',(u['id'],)) if u['role']=='teacher' else rows(sql)
    @app.post('/api/v1/attendance',status_code=201)
    def mark(body:Attendance,u=Depends(teaching)):
        g=rows('SELECT g.teacher_id FROM groups g JOIN enrollments e ON e.group_id=g.id WHERE e.id=?',(body.enrollment_id,))
        if not g: raise HTTPException(404,'Enrollment not found')
        if u['role']=='teacher' and g[0]['teacher_id']!=u['id']: raise HTTPException(403,'Forbidden')
        return insert('attendance',{**body.model_dump(),'day':body.day.isoformat()})
    @app.get('/api/v1/invoices')
    def invoices(u=Depends(finance)):
        return rows('SELECT i.*,i.amount-COALESCE(SUM(p.amount),0) AS balance FROM invoices i LEFT JOIN payments p ON p.invoice_id=i.id GROUP BY i.id')
    @app.post('/api/v1/invoices',status_code=201)
    def invoice(body:Invoice,u=Depends(finance)): return insert('invoices',body.model_dump())
    @app.get('/api/v1/payments')
    def payments(u=Depends(finance)): return rows('SELECT * FROM payments')
    @app.post('/api/v1/payments',status_code=201)
    def pay(body:Payment,u=Depends(finance)):
        try:
            with db() as c:
                c.execute('BEGIN IMMEDIATE')
                old=c.execute('SELECT * FROM payments WHERE receipt=?',(body.receipt,)).fetchone()
                if old:
                    if old['invoice_id']==body.invoice_id and old['amount']==body.amount: return dict(old)
                    raise HTTPException(409,'Receipt already used')
                i=c.execute('SELECT amount FROM invoices WHERE id=?',(body.invoice_id,)).fetchone()
                if not i: raise HTTPException(404,'Invoice not found')
                paid=c.execute('SELECT COALESCE(SUM(amount),0) FROM payments WHERE invoice_id=?',(body.invoice_id,)).fetchone()[0]
                if body.amount>i[0]-paid: raise HTTPException(409,'Payment exceeds balance')
                cur=c.execute('INSERT INTO payments(invoice_id,amount,receipt) VALUES(?,?,?)',(body.invoice_id,body.amount,body.receipt))
                return {'id':cur.lastrowid,**body.model_dump()}
        except sqlite3.IntegrityError: raise HTTPException(409,'Invalid payment')
    @app.get('/api/v1/dashboard')
    def dashboard(u=Depends(auth)):
        teacher=u['role']=='teacher'; args=(u['id'],) if teacher else ()
        where=' WHERE g.teacher_id=?' if teacher else ''
        with db() as c:
            count=lambda sql,a=(): c.execute(sql,a).fetchone()[0]
            result={'students':count("SELECT COUNT(DISTINCT s.id) FROM students s JOIN enrollments e ON e.student_id=s.id JOIN groups g ON g.id=e.group_id WHERE g.teacher_id=? AND s.status='active'",args) if teacher else count("SELECT COUNT(*) FROM students WHERE status='active'"),'groups':count('SELECT COUNT(*) FROM groups g'+where,args)}
            base=' FROM attendance a JOIN enrollments e ON e.id=a.enrollment_id JOIN groups g ON g.id=e.group_id'+where
            n=count('SELECT COUNT(*)'+base,args); present=count("SELECT COUNT(*)"+base+(' AND ' if teacher else ' WHERE ')+"a.status IN ('present','late')",args)
            result['attendance']=round(100*present/n,1) if n else 0
            if not teacher: result.update(billed=count('SELECT COALESCE(SUM(amount),0) FROM invoices'),revenue=count('SELECT COALESCE(SUM(amount),0) FROM payments'))
            return result
    return app
