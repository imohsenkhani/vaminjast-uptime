#!/usr/bin/env python3
"""Read-only health checks. Invalid-number OTP probe cannot send SMS or create an account."""
import argparse,concurrent.futures,datetime,fcntl,json,os,pathlib,socket,ssl,subprocess,time,urllib.request,urllib.error
ORIGIN='https://www.vaminjast.com'
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*a,**kw):return None
def request(url,body=None,headers=None):
 req=urllib.request.Request(url,data=json.dumps(body).encode() if body is not None else None,headers={'User-Agent':'VaminjastMonitor/1.0','Content-Type':'application/json',**(headers or {})})
 try:
  with urllib.request.build_opener(NoRedirect).open(req,timeout=8) as r:return r.status,r.read(1500000).decode('utf-8','replace'),r.headers
 except urllib.error.HTTPError as e:return e.code,e.read(8192).decode('utf-8','replace'),e.headers
PROBES=[('home','/',200,None),('mobile','/mobile',200,None),('loans','/loans',200,None),('catalogue','/api/mobile/catalogue',200,None),('login','/api/auth/otp/request',400,{'mobile':'invalid-number','termsAccepted':True,'termsVersion':'2026-12-11'}),('private-account','/api/account',401,None),('canonical','https://vaminjast.com/mobile',308,None)]
def probe(spec):
 key,path,expected,body=spec;start=time.monotonic()
 try:
  status,text,headers=request(path if path.startswith('https://') else ORIGIN+path,body,{'Origin':ORIGIN});ok=status==expected;reason='HTTP_'+str(status)
  if ok and key=='catalogue':
   data=json.loads(text);ok=isinstance(data.get('loans'),list) and len(data['loans'])>0;reason='EMPTY_OR_INVALID_CATALOGUE' if not ok else 'OK'
  if ok and key=='login':ok=json.loads(text).get('error')=='INVALID_MOBILE';reason='LOGIN_CONTRACT' if not ok else 'OK'
  if ok and key=='private-account':ok=json.loads(text).get('error')=='UNAUTHORIZED';reason='PRIVATE_ACCESS' if not ok else 'OK'
  if ok and key=='canonical':ok=headers.get('Location')==ORIGIN+'/mobile';reason='CANONICAL_REDIRECT' if not ok else 'OK'
  if ok and key in ['home','mobile','loans']:ok='وام' in text;reason='UNEXPECTED_PAGE' if not ok else 'OK'
  return {'key':key,'ok':ok,'status':status,'reason':reason,'durationMs':round((time.monotonic()-start)*1000)}
 except Exception:return {'key':key,'ok':False,'reason':'NETWORK_TLS_OR_INVALID_RESPONSE','durationMs':round((time.monotonic()-start)*1000)}
def diagnostics():
 result={}
 try:
  d=json.loads(subprocess.run(['docker','inspect','vaminjast-app'],capture_output=True,text=True,timeout=4,check=True).stdout)[0]
  result.update(appRunning=d['State']['Running'],oomKilled=d['State']['OOMKilled'],restartCount=d['RestartCount'])
 except Exception:result['dockerInspect']='UNAVAILABLE'
 try:
  st=os.statvfs('/');result['diskFreePercent']=round(st.f_bavail/st.f_blocks*100,1)
  mem=dict(line.split(':',1) for line in pathlib.Path('/proc/meminfo').read_text().splitlines());result['memoryAvailableMb']=int(mem['MemAvailable'].strip().split()[0])//1024
 except Exception:pass
 return result
def advance(state,healthy,now):
 s={**state};s['failCount']=0 if healthy else s.get('failCount',0)+1;s['goodCount']=s.get('goodCount',0)+1 if healthy else 0;event=None
 if not healthy and s['failCount']>=2:
  if not s.get('incidentActive'):s.update(incidentActive=True,openedAt=now)
  if not s.get('notifiedDown') or now-s.get('lastAlertAt',0)>=3600:event='DOWN'
 if healthy and s['goodCount']>=2 and s.get('incidentActive'):
  if s.get('notifiedDown'):event='RECOVERED'
  else:s['incidentActive']=False
 return s,event
def telegram(config,message):
 token=config.get('botToken');chat=config.get('chatId')
 if not token or not chat:return False
 try:
  status,text,_=request('https://api.telegram.org/bot'+token+'/sendMessage',{'chat_id':chat,'text':message,'disable_web_page_preview':True})
  return status==200 and json.loads(text).get('ok') is True
 except Exception:return False
LABELS={'home':'صفحه اصلی','mobile':'صفحه اپ','loans':'صفحه عمومی وام‌ها','catalogue':'API وام‌ها','login':'مسیر ورود پیامکی','private-account':'حفاظت حساب','canonical':'هدایت دامنه','resources':'منابع VPS'}
def text_for(event,checks,diag,state):
 stamp=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=3,minutes=30))).strftime('%Y-%m-%d %H:%M')
 if event=='RECOVERED':return '✅ وام اینجاست: سرویس بازیابی شد\n'+stamp+' تهران\nدو بررسی پی‌درپی موفق بود.\n'+ORIGIN
 failed=[LABELS.get(x['key'],x['key'])+': '+x.get('reason','UNKNOWN')for x in checks if not x['ok']]
 return '🔴 وام اینجاست: اختلال تأیید شد\n'+stamp+' تهران\n'+'\n'.join(failed)+('\nری‌استارت اپ: '+str(diag.get('restartCount'))+' | OOM: '+str(diag.get('oomKilled')) if 'restartCount' in diag else '\nپایش بیرونی')+'\n'+ORIGIN
def atomic(path,data):
 tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2));tmp.chmod(0o600);tmp.replace(path)
def main():
 parser=argparse.ArgumentParser();parser.add_argument('--config',default='/root/.config/vaminjast-monitor/telegram.json');parser.add_argument('--state-dir',default='/var/lib/vaminjast-monitor');parser.add_argument('--test-alert',action='store_true');parser.add_argument('--external',action='store_true');parser.add_argument('--drill',action='store_true');args=parser.parse_args()
 os.umask(0o077);directory=pathlib.Path(args.state_dir);directory.mkdir(mode=0o700,parents=True,exist_ok=True)
 with (directory/'monitor.lock').open('w') as lock:
  try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
  except BlockingIOError:return
  try:config=json.loads(pathlib.Path(args.config).read_text())
  except Exception:config={}
  if args.drill:
   drill={};sent={}
   for healthy in [False,False,True,True]:
    drill,event=advance(drill,healthy,time.time())
    if event:
     message='🧪 آزمایش مانیتورینگ؛ قطعی واقعی نیست.\n'+text_for(event,[{'key':'home','ok':healthy,'reason':'SIMULATED'}],{},drill)
     ok=telegram(config,message);sent[event]=ok
     if ok:
      drill['lastAlertAt']=time.time()
      if event=='DOWN':drill['notifiedDown']=True
      else:drill.update(incidentActive=False,notifiedDown=False)
   result={'drillOutageDelivered':sent.get('DOWN',False),'drillRecoveryDelivered':sent.get('RECOVERED',False),'productionStateModified':False};print(json.dumps(result))
   if not all([result['drillOutageDelivered'],result['drillRecoveryDelivered']]):raise SystemExit(2)
   return
  if args.test_alert:
   cadence='پایش بیرونی با نوبت درخواستی هر۵دقیقه؛ زمان اجرای GitHub ممکن است تأخیر داشته باشد.' if args.external else 'پایش روی VPS با نوبت تقریبی هر دقیقه.'
   ok=telegram(config,'🔔 مانیتورینگ وام اینجاست فعال شد. صفحه‌ها، کاتالوگ و مسیر ورود بدون ارسال پیامک بررسی می‌شوند؛ پس از دو خطای متوالی هشدار و پس از دو موفقیت پیام بازیابی می‌فرستم. '+cadence);print(json.dumps({'testAlertDelivered':ok}))
   if not ok:raise SystemExit(2)
   return
  with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:checks=list(pool.map(probe,PROBES))
  diag={} if args.external else diagnostics()
  if diag.get('appRunning') is False or diag.get('diskFreePercent',100)<5:checks.append({'key':'resources','ok':False,'reason':'APP_STOPPED_OR_DISK_CRITICAL'})
  path=directory/'state.json'
  try:state=json.loads(path.read_text())
  except Exception:state={}
  now=time.time();healthy=all(x['ok']for x in checks);state,event=advance(state,healthy,now)
  delivered=telegram(config,text_for(event,checks,diag,state)) if event else None
  if event and delivered:
   state['lastAlertAt']=now
   if event=='DOWN':state['notifiedDown']=True
   else:state.update(incidentActive=False,notifiedDown=False)
  state.update(checkedAt=datetime.datetime.now(datetime.timezone.utc).isoformat(),healthy=healthy,checks=checks,diagnostics=diag,telegramConfigured=bool(config.get('chatId')),notificationAttempted=bool(event),notificationDelivered=delivered)
  atomic(path,state);print(json.dumps({'healthy':healthy,'failedChecks':[x['key']for x in checks if not x['ok']],'telegramConfigured':state['telegramConfigured'],'notificationAttempted':bool(event),'notificationDelivered':delivered}))
  if event and not delivered:raise SystemExit(2)
if __name__=='__main__':
 try:main()
 except Exception:print(json.dumps({'monitorFailed':True,'secretsDisplayed':False}));raise SystemExit(1)
