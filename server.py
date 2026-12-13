import os,secrets,time,threading
from urllib.parse import urlsplit
from flask import Flask,request,jsonify,send_from_directory
app=Flask(__name__); app.config['MAX_CONTENT_LENGTH']=4*1024*1024
lock=threading.RLock(); keys={}; jobs={}
ADMIN=os.environ['ADMIN_KEY']; WORKER=os.environ['WORKER_KEY']; HOSTS=set(os.environ.get('ALLOWED_HOSTS','example.com').split(','))
def auth(secret): return secrets.compare_digest(request.headers.get('Authorization',''), 'Bearer '+secret)
def valid(url):
 try:
  p=urlsplit(url); return p.scheme=='https' and p.hostname in HOSTS and not p.username and not p.password and p.port in (None,443)
 except ValueError:return False
@app.get('/')
def home():return send_from_directory('.', 'index.html')
@app.post('/keys')
def issue():
 if not auth(ADMIN):return jsonify(error='unauthorized'),401
 url=(request.get_json(silent=True) or {}).get('url','')
 if not valid(url):return jsonify(error='HTTPS host must be approved by operator'),400
 key=secrets.token_urlsafe(32)
 with lock:keys[key]=url
 return jsonify(api_key=key,url=url)
@app.post('/jobs')
def submit():
 key=request.headers.get('Authorization','').removeprefix('Bearer ')
 with lock:
  if key not in keys:return jsonify(error='unauthorized'),401
  a=(request.get_json(silent=True) or {}).get('actions',[])
  if not isinstance(a,list) or not 1<=len(a)<=20 or any(not isinstance(x,dict) or x.get('action') not in ('fill','click','text','screenshot','select') for x in a):return jsonify(error='invalid actions'),400
  if sum(j['status'] in ('queued','running') for j in jobs.values())>=20:return jsonify(error='queue full'),429
  for i in list(jobs):
   if time.time()-jobs[i]['created']>7200 and jobs[i]['status'] not in ('queued','running'):del jobs[i]
  if len(jobs)>=100:return jsonify(error='capacity reached'),429
  i=secrets.token_hex(16);jobs[i]=dict(owner=key,url=keys[key],actions=a,status='queued',created=time.time());return jsonify(job_id=i),202
@app.get('/jobs/<i>')
def status(i):
 with lock:
  j=jobs.get(i)
  if not j or not auth(j['owner']):return jsonify(error='not found'),404
  return jsonify(status=j['status'],result=j.get('result'))
@app.post('/worker/next')
def next_job():
 if not auth(WORKER):return jsonify(error='unauthorized'),401
 with lock:
  for i,j in jobs.items():
   if j['status']=='running' and time.time()-j['started']>300:j.update(status='failed',result={'error':'worker timeout'})
   if j['status']=='queued':
    j.update(status='running',started=time.time());return jsonify(job_id=i,url=j['url'],actions=j['actions'])
 return jsonify(job_id=None)
@app.post('/worker/result/<i>')
def result(i):
 if not auth(WORKER):return jsonify(error='unauthorized'),401
 with lock:
  j=jobs.get(i)
  if not j or j['status']!='running':return jsonify(error='not found'),404
  d=request.get_json();j.update(status='done' if d.get('ok') else 'failed',result=d);j.pop('actions',None);return jsonify(ok=True)
