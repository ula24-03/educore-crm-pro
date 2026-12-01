import sqlite3
import pytest
from fastapi.testclient import TestClient
from app.main import create_app, ph

@pytest.fixture(scope='module')
def hashes(): return ph.hash('synthetic-password')
@pytest.fixture
def client(tmp_path,hashes):
    path=tmp_path/'test.db'; app=create_app(path)
    with sqlite3.connect(path) as c:
        c.executemany('INSERT INTO users(id,username,password,role) VALUES(?,?,?,?)',[(1,'admin',hashes,'admin'),(2,'teacher',hashes,'teacher'),(3,'accountant',hashes,'accountant'),(4,'other',hashes,'teacher')])
    return TestClient(app)
def login(c,role='admin'):
    r=c.post('/api/v1/login',json={'username':role,'password':'synthetic-password'}); assert r.status_code==200
    return {'Authorization':'Bearer '+r.json()['token']}
def post(c,h,p,d): return c.post('/api/v1/'+p,headers=h,json=d)
def get(c,h,p): return c.get('/api/v1/'+p,headers=h)
def setup(c,h):
    assert post(c,h,'students',{'name':'Demo Student'}).status_code==201
    assert post(c,h,'courses',{'name':'Python','price':100}).status_code==201
    assert post(c,h,'groups',{'name':'A','course_id':1,'teacher_id':2,'capacity':1}).status_code==201
    assert post(c,h,'enrollments',{'student_id':1,'group_id':1}).status_code==201

def test_health(client): assert client.get('/health').json()=={'status':'ok'}
def test_home(client): assert client.get('/').status_code==200
def test_unauthenticated(client): assert client.get('/api/v1/students').status_code==401
def test_invalid_login(client): assert post(client,{},'login',{'username':'admin','password':'bad'}).status_code==401
def test_login(client): assert get(client,login(client),'dashboard').status_code==200
def test_logout(client):
    h=login(client); assert post(client,h,'logout',{}).status_code==200; assert get(client,h,'dashboard').status_code==401
def test_student_create(client):
    h=login(client); assert post(client,h,'students',{'name':'Demo'}).status_code==201; assert len(get(client,h,'students').json())==1
def test_student_validation(client): assert post(client,login(client),'students',{'name':' '}).status_code==422
def test_student_edit(client):
    h=login(client); setup(client,h); assert client.put('/api/v1/students/1',headers=h,json={'name':'Updated'}).status_code==200
    assert get(client,h,'students?q=Updated').json()[0]['name']=='Updated'
def test_student_delete(client):
    h=login(client); post(client,h,'students',{'name':'Demo'}); assert client.delete('/api/v1/students/1',headers=h).status_code==200
    assert client.delete('/api/v1/students/1',headers=h).status_code==404
def test_student_fk(client):
    h=login(client); setup(client,h); assert client.delete('/api/v1/students/1',headers=h).status_code==409
def test_teacher_forbidden(client): assert post(client,login(client,'teacher'),'students',{'name':'Demo'}).status_code==403
def test_teacher_scope(client):
    h=login(client); setup(client,h); assert len(get(client,login(client,'teacher'),'students').json())==1; assert get(client,login(client,'other'),'students').json()==[]
def test_group_capacity(client):
    h=login(client); setup(client,h); post(client,h,'students',{'name':'Second'}); assert post(client,h,'enrollments',{'student_id':2,'group_id':1}).status_code==409
def test_duplicate_enrollment(client):
    h=login(client); setup(client,h); assert post(client,h,'enrollments',{'student_id':1,'group_id':1}).status_code==409
def test_attendance(client):
    h=login(client); setup(client,h); t=login(client,'teacher'); d={'enrollment_id':1,'day':'2026-11-27','status':'present'}; assert post(client,t,'attendance',d).status_code==201; assert post(client,t,'attendance',d).status_code==409; assert get(client,t,'dashboard').json()['attendance']==100
def test_attendance_other_teacher(client):
    h=login(client); setup(client,h); assert post(client,login(client,'other'),'attendance',{'enrollment_id':1,'day':'2026-11-27','status':'present'}).status_code==403
def test_finance_forbidden(client): assert get(client,login(client,'teacher'),'invoices').status_code==403
def test_payment(client):
    h=login(client); setup(client,h); f=login(client,'accountant'); assert post(client,f,'invoices',{'enrollment_id':1,'amount':100,'period':'2026-11'}).status_code==201
    d={'invoice_id':1,'amount':40,'receipt':'demo-1'}; assert post(client,f,'payments',d).status_code==201; assert post(client,f,'payments',d).status_code==201
    assert get(client,f,'invoices').json()[0]['balance']==60
    assert post(client,f,'payments',{'invoice_id':1,'amount':61,'receipt':'demo-2'}).status_code==409
    assert get(client,f,'dashboard').json()['revenue']==40
def test_invalid_payment(client): assert post(client,login(client),'payments',{'invoice_id':1,'amount':0,'receipt':'demo'}).status_code==422
def test_pagination(client):
    h=login(client); post(client,h,'students',{'name':'One'}); post(client,h,'students',{'name':'Two'}); assert get(client,h,'students?limit=1&offset=1').json()[0]['name']=='Two'
def test_course_crud(client):
    h=login(client); assert post(client,h,'courses',{'name':'Math','price':100}).status_code==201
    assert client.put('/api/v1/courses/1',headers=h,json={'name':'Algebra','price':200}).status_code==200
    assert client.delete('/api/v1/courses/1',headers=h).status_code==200

def test_group_crud(client):
    h=login(client); post(client,h,'courses',{'name':'Math','price':100})
    g={'name':'A','course_id':1,'teacher_id':2,'capacity':2}
    assert post(client,h,'groups',g).status_code==201
    assert client.put('/api/v1/groups/1',headers=h,json={**g,'capacity':3}).status_code==200
    assert client.delete('/api/v1/groups/1',headers=h).status_code==200

def test_directory_status_and_search_respect_teacher_scope(client):
    admin = login(client)
    setup(client, admin)
    post(client, admin, 'students', {'name': 'Demo archived', 'status': 'inactive'})
    path = 'students?q=Demo&status=inactive&limit=1'
    assert [s['name'] for s in get(client, admin, path).json()] == ['Demo archived']
    assert get(client, login(client, 'teacher'), path).json() == []
    assert get(client, admin, 'students?status=unknown').status_code == 422
