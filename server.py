import os,json,time,sqlite3,secrets,hmac
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from pathlib import Path
ROOT=Path(__file__).parent
DB=os.getenv('DB_PATH',str(ROOT/'results.db'))
def db():
 c=sqlite3.connect(DB); c.execute('CREATE TABLE IF NOT EXISTS rooms (id TEXT PRIMARY KEY, secret TEXT, state TEXT)'); return c
class Handler(BaseHTTPRequestHandler):
 def send(self,data,status=200,typ='application/json'):
  b=json.dumps(data).encode() if typ=='application/json' else data; self.send_response(status); self.send_header('Content-Type',typ); self.send_header('Cache-Control','no-store'); self.end_headers(); self.wfile.write(b)
 def do_GET(self):
  if self.path=='/clock': return self.send({'now':time.time()*1000})
  if self.path=='/': return self.send((ROOT/'index.html').read_bytes(),typ='text/html; charset=utf-8')
  self.send({},404)
 def do_POST(self):
  try:
   n=int(self.headers.get('Content-Length',0)); assert 0<n<2000000; p=json.loads(self.rfile.read(n)); action=p['action']
   with db() as c:
    c.execute('BEGIN IMMEDIATE')
    if action=='create':
     room=secrets.token_urlsafe(8); key=secrets.token_urlsafe(18); s={'run':None,'results':[]}; c.execute('INSERT INTO rooms VALUES (?,?,?)',(room,key,json.dumps(s))); return self.send({'room':room,'key':key})
    row=c.execute('SELECT secret,state FROM rooms WHERE id=?',(p['room'],)).fetchone()
    if not row or not hmac.compare_digest(row[0],str(p['key'])): return self.send({'error':'Zugang ungültig'},403)
    s=json.loads(row[1]); r=s['run']
    if action=='arm':
     d=float(p['distance']); assert 0<d<=10000; names=[x.strip()[:60] for x in p['names'] if x.strip()][:8]; assert names
     s['run']={'id':secrets.token_hex(8),'start':time.time()*1000+7000+secrets.randbelow(3000),'distance':d,'names':names,'events':{},'false':[],'reaction':{}}
    elif action=='event':
     assert r and p['run']==r['id']; lane=int(p['lane']); assert 0<=lane<len(r['names']); t=float(p['t']); assert abs(t-time.time()*1000)<30000; kind=p['kind']; k=str(lane)
     if kind=='start':
      if t<r['start']-100: r['false']=list(set(r['false']+[lane]))
      elif t>=r['start']: r['reaction'].setdefault(k,round((t-r['start'])/1000,3))
     elif kind in ('finish','split') and t>=r['start']:
      pos=r['distance'] if kind=='finish' else float(p['position']); assert 0<pos<=r['distance']; e=r['events'].setdefault(k,{}); e.setdefault(str(pos),round((t-r['start'])/1000,3))
      if kind=='finish' and not any(x['run']==r['id'] and x['lane']==lane for x in s['results']):
       s['results'].append({'run':r['id'],'lane':lane,'name':r['names'][lane],'distance':r['distance'],'time':e[str(pos)],'reaction':r['reaction'].get(k),'false':lane in r['false'],'splits':e.copy(),'date':time.strftime('%Y-%m-%d')})
     for x in s['results']:
      if x['run']==r['id'] and x['lane']==lane: x.update(false=lane in r['false'],reaction=r['reaction'].get(k),splits=r['events'].get(k,{}).copy())
    elif action!='state': return self.send({},400)
    c.execute('UPDATE rooms SET state=? WHERE id=?',(json.dumps(s),p['room']))
   self.send(s)
  except Exception: self.send({'error':'Ungültige Anfrage oder Serverfehler'},400)
if __name__=='__main__': ThreadingHTTPServer(('0.0.0.0',int(os.getenv('PORT','8000'))),Handler).serve_forever()
