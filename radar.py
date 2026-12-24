"""CS2 radar: quotes, confirmed CSFloat purchases, local logs and optional Discord notices."""
import csv, datetime as dt, getpass, json, math, os, re, time
from pathlib import Path
from urllib import request, parse, error
items = [s+" (Field-Tested)" for s in ("AK-47 | Slate","AWP | Atheris","M4A1-S | Black Lotus")]
channels = ["收購通知","出售通知","每日損益","風險警告"]
folder = Path(os.getenv('LOCALAPPDATA',str(Path.home()))) / 'CS2Radar'
zone = dt.timezone(dt.timedelta(hours=8))
def now(): return dt.datetime.now(zone)
import runtime4 as rt
APP_VERSION="6.0.1"
class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self,*args): return None
import sys, ctypes, threading, queue, webbrowser
from tkinter import Tk, StringVar, Text, ttk, messagebox
from ctypes import wintypes as w
import tkinter as tk
def fetch(url,body=None,key=''):
    hdr={'User-Agent':'CS2Radar/5.0','Accept':'application/json'}
    if key:
        if not re.fullmatch(r'https://csfloat\.com/api/v1/history/[^/?#]+/graph',url) and url not in (BUY,'https://csfloat.com/api/v1/me') and not url.startswith('https://csfloat.com/api/v1/listings?'):raise ValueError()
        hdr['Authorization']=key
    if body is not None:hdr['Content-Type']='application/json'
    req=request.Request(url,None if body is None else json.dumps(body).encode(),hdr)
    with request.build_opener(NoRedirect).open(req,timeout=8) as r:
        raw=r.read();return json.loads(raw) if raw else {}
def valid(url):
    return bool(re.fullmatch(r'https://discord\.com/api(?:/v\d+)?/webhooks/[0-9]{10,24}/[a-zA-Z0-9_.-]{20,}',url))
def reason(e):
    return 'HTTP '+str(e.code) if isinstance(e,error.HTTPError) else type(e).__name__
def backup():
    obj=fetch('https://market.csgo.com/api/v2/prices/USD.json')
    if obj.get('currency','USD')!='USD' or obj.get('success') is False: raise ValueError()
    if obj.get('time') and abs(time.time()-float(obj['time']))>3600: raise ValueError()
    data={}
    for row in obj['items']:
        n=row.get('market_hash_name')
        if isinstance(n,str) and n and len(n)<180 and not any(ord(ch)<32 for ch in n):
            try:p=float(row['price'])
            except (KeyError,ValueError,TypeError):continue
            if 0<p<1000000:data[n]=min(p,data.get(n,p))
    if not data:raise ValueError()
    return data
def protect(raw,decode=False):
    class Blob(ctypes.Structure):
        _fields_=[('size',w.DWORD),('data',ctypes.c_void_p)]
    buf=ctypes.create_string_buffer(raw)
    src=Blob(len(raw),ctypes.addressof(buf)); dst=Blob()
    lib=ctypes.windll.crypt32
    fn=lib.CryptUnprotectData if decode else lib.CryptProtectData
    if not fn(ctypes.byref(src),None,None,None,None,1,ctypes.byref(dst)):raise OSError()
    try:return ctypes.string_at(dst.data,dst.size)
    finally:ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(dst.data))
events=queue.Queue()
def log(s):events.put(('log',s))
def post(c,i,msg,retry=True):
    u=c['hooks'][i].strip()
    def report(s):
        line=now().strftime('%H:%M')+' '+channels[i]+' · '+s
        events.put(('delivery',(i,line)))
    if not u:report('尚未填網址');return False
    try:
        if not valid(u):report('網址格式錯誤');return False
        for attempt in range(2):
            try:
                res=fetch(u+'?wait=true',dict(content=msg[:1800],allowed_mentions={'parse':[]}))
                break
            except error.HTTPError as ex:
                if ex.code!=429 or attempt:raise
                try:delay=float(ex.headers['Retry-After'])
                except Exception:
                    try:delay=float(json.load(ex)['retry_after'])
                    except Exception:delay=999
                if not 0<=delay<=10:raise
                time.sleep(delay+.05)
        if not res.get('id'):raise ValueError()
        report('Discord 已收件 #'+str(res['id'])[-6:]);return True
    except Exception as e:
        code=getattr(e,'code',0)
        why={401:'授權失效',403:'權限不足',404:'網址已失效，請換新',429:'發送過快，稍後重試'}.get(code,'請檢查網路或網址')
        report(reason(e)+' '+why)
        if retry and (not code or code==429 or code>=500) and '測試' not in msg:
            try:
                import hashlib
                directory=folder/'retry6';directory.mkdir(exist_ok=True)
                token=hashlib.sha256(u.encode()).hexdigest()
                if len(list(directory.glob('*.json')))<60:
                    writefile(directory/(uuid.uuid4().hex+'.json'),dict(channel=i,token=token,stamp=time.time(),msg=msg[:1800]))
            except OSError:log('暫時無法保存通知')
        return False
retry_lock=threading.Lock()
def retry_notices(c):
    import hashlib
    if not retry_lock.acquire(False):return
    try:
        for path in sorted((folder/'retry6').glob('*.json')):
            try:
                job=rt.read(path,{});i=job['channel'];age=time.time()-job['stamp']
                if age<60:continue
                if age>3600 or hashlib.sha256(c['hooks'][i].strip().encode()).hexdigest()!=job['token'] or i==2 and not c.get('summary',True):
                    path.unlink();continue
                if post(c,i,'【延遲補發，勿依舊報價下單】'+moment(job['stamp'])+'\n'+job['msg'][:1700],False):path.unlink()
                else:break
            except Exception:continue
    finally:retry_lock.release()
def digest(c,text):
    if len(text)>1750:
        parts=['']
        for line in text.splitlines():
            if len(parts[-1])+len(line)>1748:parts.append('')
            parts[-1]+=line+'\n'
        return all([digest(c,x[i:i+1750]) for x in parts if x.strip() for i in range(0,len(x),1750)])
    if post(c,2,text):return True
    if c['hooks'][3]:return post(c,3,'每日損益頻道無法收件，請檢查設定。\n'+text)
    return False
def startup_notice(c,monitor):
    f=folder/'notice5.json'
    if not any(c['hooks']):
        events.put(('testresult',0));return
    if rt.read(f,{}).get('version')!=APP_VERSION:
        done=[post(c,i,'【雷達 '+APP_VERSION+' 連線測試】'+channels[i]+'。僅檢查通知，未下單。') for i in range(4)]
        events.put(('testresult',sum(done)))
        if all(ok or not u for ok,u in zip(done,c['hooks'])):writefile(f,dict(version=APP_VERSION))
        if not all(done):
            failed='、'.join(n for n,ok in zip(channels,done) if not ok)
            if done[2] or done[3]:post(c,2 if done[2] else 3,'通知未接通或未設定：'+failed+'。請看雷達紀錄。')
    else:digest(c,'慧嫝雷達 '+APP_VERSION+' 已啟動。'+('自動掃描開啟。' if monitor else '自動掃描已關閉。'))
def offers(rows):
    for r in rows:
        i=r.get('item') or {};n=i.get('market_hash_name');p=r.get('price')
        if not n or not isinstance(n,str) or n[:1] in '=+-@':continue
        if type(p)!=int or p<=0 or r.get('type')!='buy_now' or r.get('state','listed')!='listed':continue
        ref=r.get('reference') or {}
        if not isinstance(ref,dict):ref={}
        b=ref.get('base_price') or r.get('reference_price')
        yield n,(p/100,b/100 if type(b)==int and b>0 else 0,str(r.get('id','')))
import statistics,gzip
def steamurl(n):return 'https://steamcommunity.com/market/listings/730/'+parse.quote(n,safe='')
PUBLIC='Steam 公開市集'
class ListingRedirect(request.HTTPRedirectHandler):
    max_redirections=2
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not re.fullmatch('https://steamcommunity[.]com/market/listings/730/G[0-9A-Fa-f]+',newurl):return None
        return super().redirect_request(req,fp,code,msg,headers,newurl)
def readpage(n):
    req=request.Request(steamurl(n),headers={'User-Agent':'CS2Radar/6.0.1','Accept-Encoding':'gzip','Accept-Language':'zh-TW,en;q=0.7'})
    with request.build_opener(ListingRedirect).open(req,timeout=9) as response:
        f=gzip.GzipFile(fileobj=response) if response.headers.get('Content-Encoding')=='gzip' else response
        return f.read(4000000).decode('utf8')
def public_quote(n,html,fx,nowts):
    # Decode only the public chart and order book, never execute page scripts.
    decoder=json.JSONDecoder()
    s=html.replace(chr(92)+'"','"')
    def field(key):
        mark='"queryKey":["market","'+key+'",730,'
        end=s.index(mark)
        if decoder.raw_decode(s,end+len(mark))[0]!=n:raise ValueError('品名不同')
        i=s.rindex('"state":{"data":',0,end)+len('"state":')
        state=decoder.raw_decode(s,i)[0]
        if state['status']!='success':raise ValueError('無報價')
        return state['data'],state['dataUpdatedAt']/1000
    hist,_=field('pricehistory');book,t=field('orderbook')
    currency=book['eCurrency']
    if currency!=hist['ecurrency'] or currency not in (1,30) or abs(nowts-t)>1800:raise ValueError('幣別或時間')
    days=[0]*30;daily=[[] for _ in days];prices=[];seen=set()
    end=int(nowts//3600)*3600;start=end-30*86400
    for row in hist['prices']:
        stamp=row['time'];v=row['purchases'];p=row['price_median']
        if type(stamp)!=int or not start<=stamp<end or stamp in seen or type(v)!=int or v<=0 or not 0<p<1e7:continue
        idx=(stamp-start)//86400
        seen.add(stamp);days[idx]+=v;daily[idx].append(p)
        if idx>=23:prices.append(p)
    if not prices or end-max(seen)>86400:raise ValueError('成交資料太舊')
    med=[statistics.median(d) for d in daily if d]
    base=statistics.median(daily[-8] or next(d for d in daily[-7:] if d))
    stats=dict(bid=round(book['amtMaxBuyOrder']/100*(fx if currency==1 else 1),2),active=len(med),volume=sum(days),cv=statistics.pstdev(med)/statistics.mean(med),jump=med[-1]/base-1)
    mid=statistics.median(prices)
    pairs=book['rgCompactBuyOrders']
    if not pairs or len(pairs)%2 or pairs[0]!=book['amtMaxBuyOrder']:raise ValueError('缺買單')
    bids=[];prev=math.inf
    for price,q in zip(pairs[::2],pairs[1::2]):
        if type(price)!=int or type(q)!=int or q<=0 or not 0<price<prev:raise ValueError('錯誤買單')
        prev=price
        # Steam quotes in hundredths. TWD trades in whole dollars, USD in cents.
        mult=1 if currency==30 else 100
        gross=math.floor(min(price/100,mid)*.95*mult)
        net=max(0,min(gross-2,math.floor(gross/1.15)))
        received=net if currency==30 else math.floor(net*fx)/100
        if received:bids.append((received,q))
    if not bids:raise ValueError('買價不足')
    return (days[-7:],bids,t,PUBLIC),stats
def free_scan(session,c,active,fx,started,ready=None):
    opts=[n for n in c.get('extra',{}) if eligible(n)]
    watch=[n for n in c['names'] if eligible(n)]
    common=catalog0[-5:]+['Fever Case','Gallery Case','Prisma 2 Case','Clutch Case','CS20 Case','Snakebite Case','Spectrum 2 Case','Prisma Case','Danger Zone Case','Horizon Case','Chroma 3 Case','Paris 2023 Legends Sticker Capsule','Paris 2023 Challengers Sticker Capsule','Paris 2023 Contenders Sticker Capsule']
    limit=min(c['capital']*c['cfg']['share']/100,c['budget'])
    ext=[n for n,v in session.market.items() if eligible(n) and 0<v*fx*(1+c['cfg']['marketfee']/100)<=limit and n not in common]
    refs=session.refs if time.time()-session.ref_time<7200 else {}
    ext.sort(key=lambda n:refs.get(n,0)/session.market[n],reverse=True)
    def take(seq,key,count):
        i=getattr(session,key,0)%max(len(seq),1)
        setattr(session,key,i+count)
        return (seq[i:]+seq[:i])[:count]
    priority=take(list(dict.fromkeys(opts+sorted(active)+watch)),'priority',3)
    names=list(dict.fromkeys(priority+take(common,'catalog',4)+take(ext,'external',32)+common))[:36]
    events.put(('progress',(0,len(names))))
    out={};ignored=0;issue=''
    if session.steam_until>time.time():return [],{},'Steam 暫停查詢，稍後會自動再試。'
    pool=futures.ThreadPoolExecutor(max_workers=3)
    jobs={};ticket=0
    def accept(n,entry,metrics):
        out[n]=entry;c.setdefault('metrics',{})[n]=metrics
        if ready and eligible(n) and not risk(entry[0],metrics,c['cfg']):ready(n)
    try:
        while not c['cancel'].is_set() and (ticket<len(names) or jobs):
            if ticket<len(names) and len(jobs)<3:
                n=names[ticket];cached=session.quotes.get(n)
                if cached and abs(time.time()-cached[0][2])<=600 and cached[2]==fx:
                    accept(n,*cached[:2]);ticket+=1;continue
                if ticket and time.monotonic()-started>26:
                    ticket=len(names);issue='時間到，保留已核價品項'
                else:
                    delay=session.next_steam-time.monotonic()
                    if delay<=0 or not jobs:
                        if delay>0 and c['cancel'].wait(delay):break
                        ticket+=1;log(f'查成交與買單 {ticket}/{len(names)} · {display(n)}')
                        session.next_steam=time.monotonic()+1.5
                        jobs[pool.submit(readpage,n)]=n
            if not jobs:break
            for task in futures.wait(jobs,timeout=.12,return_when=futures.FIRST_COMPLETED).done:
                n=jobs.pop(task)
                try:
                    entry,metrics=public_quote(n,task.result(),fx,time.time())
                    session.quotes[n]=(entry,metrics,fx);accept(n,entry,metrics)
                except error.HTTPError as ex:
                    ignored+=1
                    if ex.code in (401,403,429):
                        try:delay=int(ex.headers.get('Retry-After','1800'))
                        except Exception:delay=1800
                        session.steam_until=time.time()+max(1800,delay)
                        issue='Steam 暫停查詢 HTTP '+str(ex.code);ticket=len(names)
                except Exception as ex:
                    ignored+=1;log(n+' 已跳過 '+reason(ex))
                events.put(('progress',(len(out)+ignored,len(names))))
    finally:pool.shutdown(wait=False,cancel_futures=True)
    # Pool previous batches only while Steam data is fresh.
    for n,(entry,metrics,rate) in session.quotes.items():
        if n not in out and len(out)<20 and abs(time.time()-entry[2])<=600 and rate==fx and eligible(n):
            out[n]=entry;c.setdefault('metrics',{})[n]=metrics
            if ready and not risk(entry[0],metrics,c['cfg']):ready(n)
    session.quotes={k:v for k,v in session.quotes.items() if abs(time.time()-v[0][2])<900}
    if ignored and not issue:issue=f'已跳過 {ignored} 款缺報價或成交資料的商品。'
    events.put(('progress',(len(out)+ignored,len(names))))
    return list(out),out,issue
DAY=86400
def policy():return dict(reserve=20,share=25,participation=5,objective=6,minimum=1,daily=0,bulk=100,marketfee=5,interval=30,paper=True,adapt=True,waitdays=1,monthly=3000,velocity=100)
def saved_policy(saved):
    # Only migrate the previous factory thresholds. Preserve user-defined limits.
    cfg={**policy(),**saved}
    if 'profile6' not in saved and all(saved.get(k,v)==v for k,v in [('objective',10),('minimum',30),('daily',10)]):
        cfg.update(objective=6,minimum=1,daily=0)
    return cfg
def moment(t):return dt.datetime.fromtimestamp(t,zone).strftime('%Y-%m-%d %H:%M')
def ledger():
    f=folder/'ledger5.json'
    if not f.exists():return dict(actual=[],paper=[],quotes={},history=[],last='',started=0)
    d=json.loads(f.read_text(encoding='utf8'))
    if not isinstance(d.get('actual'),list) or not isinstance(d.get('paper'),list):raise ValueError('帳本格式')
    return d
def persist(d):writefile(folder/'ledger5.json',d)
def eligible(n):
    return n.startswith(('Sticker | ','Music Kit | ','Charm | ','Patch | ','Sealed Graffiti | ')) or n.endswith((' Case',' Capsule',' Souvenir Package')) or n.startswith('Autograph Capsule | ')
def risk(days,metrics,settings=None):
    settings=settings or policy()
    if len(days)!=7 or min(days)<1 or liquid(days)<settings["velocity"]:return '週成交不足'
    if not metrics or metrics.get('active',0)<25 or metrics.get('volume',0)<settings['monthly']:return '月資料不足'
    if metrics['jump']>.30:return '七天暴漲'
    if metrics['cv']>.20:return '波動過高'
    return ''
def liquid(days):
    return min(sum(days)/7,statistics.median(days),days[-1])
def complete(x):return x['sold']==x['qty']
def realized(x):return x.get('cash',x['received'])-x['cost']
def weights(rows,name):
    done=[x for x in rows if x['name']==name and complete(x) and not x['sim']]
    if len(done)<5:return 1.
    return min(1.15,max(.65,1+statistics.median((x['received']-x['target'])/x['cost'] for x in done[-20:])))
def rank(lots,flow,fx,c):
    if not fx:return []
    cfg={**policy(),**c.get('cfg',{})};capital=c.get('capital',3000)
    rate=cfg.get('cashrate',0)
    factor=rate/100 if rate else 1
    actual=c.get('actual',[])
    held={}
    for x in actual:
        if not complete(x):held[x['name']]=held.get(x['name'],0)+x['cost']*(1-x['sold']/x['qty'])
    remaining=max(0,math.floor((capital*(1-cfg['reserve']/100)-sum(held.values()))*100))
    wallets={'CSFloat':c.get('available'),'Market.CSGO':number(c['money'][4]) if c['money'][4] else None,'8591':number(c['money'][3]) if c['money'][3] else None}
    wallets={k:None if v is None else math.floor(v*100) for k,v in wallets.items()}
    candidates=[];blocked=c.setdefault('blocked',{})
    for n,byid in lots.items():
        if not eligible(n):blocked[n]='排除類別';continue
        if n not in flow:blocked[n]='缺 Steam 買單或成交';continue
        days,bids,t,src=flow[n]
        metrics=c.get('metrics',{}).get(n)
        rejection=risk(days,metrics,cfg)
        if abs(time.time()-t)>1800:rejection='行情已過期'
        if src!=PUBLIC:rejection='月資料不足'
        if rejection:blocked[n]=rejection;continue
        speed=liquid(days)
        cap=1 if speed<cfg['bulk'] else int(speed*cfg['participation']/100)
        cap=min(cap,500)
        bids_net=[round(net*100) for net,v in bids[:500] for _ in range(min(v,cap))][:cap]
        ceiling=math.floor((capital*cfg['share']/100-held.get(n,0))*100)
        sources={'CSFloat':[(math.ceil(p*fx*(1+c['entry']/100)*100-1e-8),i) for i,p in byid.items()]}
        for venue,(price,q,at) in c.get('extra',{}).get(n,{}).items():
            if 0<=time.time()-at<=1800 and venue in ('8591','Market.CSGO'):
                sources[venue]=[(math.ceil(price*100-1e-8),venue)]*min(cap,q)
        choices=[]
        for venue,offers_ in sources.items():
            units=[];cost=0
            for (a,k),b in zip(sorted(offers_),bids_net):
                if not 0<a<math.floor(b*factor) or a>c['budget']*100 or cost+a>ceiling:break
                units.append((a,b,k));cost+=a
            if not units:continue
            choices.append((units[0][0],venue))
            def make(units,n=n,venue=venue,days=days,src=src,t=t,metrics=metrics,rejection=rejection,speed=speed,choices=choices):
                cost=sum(u[0] for u in units)/100;net=sum(u[1] for u in units)/100
                gain=round(net-cost,2);roi=gain/cost
                profit=round(math.floor(sum(u[1] for u in units)*factor)/100-cost,2)
                stress=[round(sum(math.floor(u[1]*factor*p/95) for u in units)/100-cost,2) for p in (90,80,70)]
                sell=max(1,math.ceil(len(units)/max(.01,speed*.01)))
                weight=weights(actual,n) if cfg['adapt'] else 1
                why=rejection or ('餘額未知' if wallets[venue] is None else '跌價風險' if stress[0]<=0 else '未達門檻' if profit*100+1e-8<cost*cfg['objective'] or profit<cfg['minimum'] else '達標')
                return dict(name=n,units=units,cost=cost,net=net,gain=gain,profit=profit,rate=rate,roi=roi,days=days,src=src,t=t,why=why,
                    tone='綠' if why=='達標' else '黃',venue=venue,sell=sell,stress=stress,metrics=metrics,choices=choices,
                    weight=weight,cycle=(7+cfg['waitdays']+sell),score=profit/(7+cfg['waitdays']+sell)*weight/(1+float((metrics or {}).get('cv',0))*3))
            limit=c['rules'][c['names'].index(n)][0] if n in c.get('names',[]) else 0
            possible=[];spent=0;best=None;total_net=0;worst=0
            for u in units:
                if wallets[venue] is not None and spent+u[0]>wallets[venue]:break
                if limit and u[0]>limit*100:break
                possible.append(u);spent+=u[0];total_net+=math.floor(u[1]*factor);worst+=math.floor(u[1]*factor*90/95)
                if (worst>spent and total_net-spent>=cfg['minimum']*100 and
                        (total_net-spent)*100>=spent*cfg['objective'] and wallets[venue] is not None):
                    best=len(possible)
            if best:
                candidates.append((make(possible[:best]),make))
            elif possible:blocked[n]='餘額或差額未達標'
        if not choices:blocked[n]='換現後不划算' if rate else '扣費後無差額或超額'
    key=lambda r:(r['tone']=='綠',r['score']/max(.01,r['cost'])**.5)
    def allocate(power,remaining,wallets):
        plan=[];used=set()
        for r,make in sorted(candidates,key=lambda pair:pair[0]['score']/max(.01,pair[0]['cost'])**power,reverse=True):
            n=r['name'];v=r['venue']
            if n in used:continue
            keep=[];total=0
            for u in r['units']:
                if total+u[0]>remaining or wallets[v] is not None and total+u[0]>wallets[v]:break
                keep.append(u);total+=u[0]
            if keep:
                result=make(keep)
                if result['tone']=='綠':
                    remaining-=total
                    if wallets[v] is not None:wallets[v]-=total
                    plan.append(result);used.add(n)
            if len(plan)==20:break
        return plan
    plan=max((allocate(power,remaining,wallets.copy()) for power in (0,.5,1)),key=lambda rows:sum(y['score'] for y in rows))
    if sum(r['profit'] for r in plan)+1e-8<cfg['daily']*min(1,capital/3000)*max([1]+[r['cycle'] for r in plan]):
        for r in plan:blocked[r['name']]='整輪每日差額不足'
        return []
    for row in plan:
        if row['venue']=='CSFloat':
            row['usd_cents']=sum(round(lots[row['name']][i]*100) for _,_,i in row['units'])
        if not rate or row['venue']=='Market.CSGO':
            row['tone']='黃';row['why']='換現比例未填' if not rate else '請先確認外站庫存'
    return sorted(plan,key=key,reverse=True)
def lot(name,q,cost,t,venue,target,sim=False):
    return dict(name=name,qty=q,cost=cost,start=t,unlock=t+7*DAY,venue=venue,target=target,sim=sim,sold=0,received=0.,fills=[])
def fill(x,q,net,t):
    if t<x['unlock'] or not 0<q<=x['qty']-x['sold'] or net<0 or not math.isfinite(net):raise ValueError()
    x['sold']+=q;x['received']=round(x['received']+net,2);x['fills'].append([t,q,net])
    if complete(x):x['end']=t
def step(rows,frame,threshold=0):
    ts=frame['time'];left=frame.get('capital',3000)-sum(x['cost'] for x in rows)
    for x in rows:
        if complete(x) or ts<x['unlock'] or x['name'] not in frame['exit']:continue
        prices=frame['exit'][x['name']][:x['qty']-x['sold']]
        if prices:fill(x,len(prices),sum(prices)/100,ts)
    for n,q,cost,target,v in frame['buy']:
        if cost>left+.00001 or target<cost*(1+threshold/100) or any(x['name']==n and not complete(x) for x in rows):continue
        rows.append(lot(n,q,cost,ts,v,target,True));left-=cost
def replay(frames,threshold):
    rows=[]
    for frame in frames:step(rows,frame,threshold)
    return rows
def simulate(d,flow,picks,ts,day,capital=3000):
    if not flow or d['last']==day:return
    exits={}
    tracked={x['name'] for x in d['paper']}
    tracked.update(b[0] for frame in d['history'] for b in frame['buy'])
    for n,(days,bids,t,src) in flow.items():
        if abs(ts-t)>1800 or src!=PUBLIC or n not in tracked:continue
        limit=min(500,int(liquid(days)*.05))
        prices=[]
        for price,q in bids:
            if len(prices)>=limit or price<=0:break
            prices.extend([round(price*100)]*min(q,limit-len(prices)))
        if prices:exits[n]=prices
    buys=[[r['name'],len(r['units']),r['cost'],r['net'],r['venue']] for r in picks if r['src']==PUBLIC and r['venue']=='CSFloat']
    if not exits and not buys and not any(row[3]==PUBLIC for row in flow.values()):return
    if not d['started']:d['started']=ts
    frame=dict(time=ts,buy=buys,exit=exits,capital=capital)
    d['last']=day;d['history'].append(frame);step(d['paper'],frame)
def results(rows):
    done=[x for x in rows if complete(x)]
    if not done:return '已結案 0 筆，尚無勝率或報酬資料'
    gains=[x['received']-x['cost'] for x in done]
    return f"結案 {len(done)} 筆｜正差額 {sum(x>0 for x in gains)/len(done):.0%}｜平均差額率 {statistics.mean(g/x['cost'] for g,x in zip(gains,done)):+.1%}｜最大單筆虧損 {min(0,min(gains)):.2f}｜錢包總差額 {sum(gains):+.2f}"
def loopcalc(cost,wallet,buy,sale,fee,withdraw,fixed,days):
    if min(cost,buy,days)<=0 or max(fee,withdraw)>=100:raise ValueError()
    qty=round(wallet*100)//round(buy*100)
    cash=qty*sale*(1-fee/100)*(1-withdraw/100)-fixed
    return f'可買 {qty} 件，剩餘錢包 {wallet-qty*buy:.2f}，錢包差額率 {wallet/cost-1:+.1%}\n現金估收 {cash:.2f}，淨損益 {cash-cost:+.2f}，現金報酬率 {cash/cost-1:+.2%}，平均每天 {(cash/cost-1)/days:+.2%}'
class Session:
    def __init__(self):
        self.refs={};self.ref_time=0;self.last={};self.old={};self.day='';self.fx=None;self.until=0;self.block=False;self.cursor=0;self.catalog=0;self.market={};self.lastmarket=0;self.steam_until=0;self.next_steam=0;self.quotes={};self.offers={};self.next_float=0
    def scan(self,c):
        if (folder/'retry6').exists():threading.Thread(target=retry_notices,args=(c,),daemon=True).start()
        def alert(i,label,msg):
            if time.time()-self.last.get(label,0)>(1800 if i==0 else 3600):
                if post(c,i,msg):self.last[label]=time.time()
            else:log(msg)
        started=time.monotonic()
        stop=c['cancel']
        def empty(reason):
            events.put(('flow',{}));events.put(('blocked',{}))
            events.put(('data',(self.market if time.time()-self.lastmarket<1800 else {},{},c.get('fx') or (self.fx[1] if self.fx else 0),[],0,reason)))
            log(reason)
            if stop.is_set():return
            tag='setup:'+reason
            if c.get('summary',True) or time.time()-self.last.get(tag,0)>3600:
                delivered=post(c,3,'掃描中止｜'+reason) if c['hooks'][3] and time.time()-self.last.get(tag,0)>3600 else False
                if c.get('summary',True):delivered=post(c,2,'掃描中止｜'+reason) or delivered
                if delivered:self.last[tag]=time.time()
        if self.until>time.time():log('CSFloat 限流中，仍檢查其他平台')
        stamp=now();day=stamp.date().isoformat();fx=c['fx']
        if not fx:
            try:
                if not self.fx or self.fx[0]!=day:
                    a=fetch('https://open.er-api.com/v6/latest/USD')
                    if abs(time.time()-a['time_last_update_unix'])>172800:raise ValueError()
                    x=float(a['rates']['TWD'])
                    if not 0<x<1000:raise ValueError()
                    self.fx=(day,x)
                fx=self.fx[1]
            except Exception as e:log('無匯率，請手動填入。'+reason(e))
        if not fx:return empty('缺台幣匯率，停止本輪。')
        bal=None
        if c['key'] and c.get('sync') and not self.block and time.time()>=self.until:
            try:
                u=fetch('https://csfloat.com/api/v1/me',key=c['key'])['user']
                if u.get('currency','USD')!='USD' or type(u['balance'])!=int:raise ValueError()
                bal=(u['balance']/100,u['pending_balance']/100 if type(u.get('pending_balance'))==int else None)
            except Exception as e:
                log('CSFloat 餘額未取得 '+reason(e))
                if getattr(e,'code',0)==429:self.until=time.time()+3600
        events.put(('wallet',bal))
        if stop.is_set():return
        c['available']=bal[0]*fx if bal else (float(c['money'][0]) if c['money'][0] else None)
        d=ledger();c['actual']=d['actual'];cfg={**policy(),**c.get('cfg',{})}
        held=sum(x['cost']*(1-x['sold']/x['qty']) for x in d['actual'] if not complete(x))
        limit=min(c['budget'],c['capital']*cfg['share']/100,max(0,c['capital']*(1-cfg['reserve']/100)-held))
        maxusd=math.floor(100*min(c['available'] or 0,limit)/fx/(1+c['entry']/100))
        lots={};owners={};market={};live={};problem=''
        preview=c['available'] is None
        if preview:maxusd=math.floor(100*limit/fx/(1+c['entry']/100))
        if not maxusd and not c.get('money',['']*5)[4] and not c.get('extra') and not d['actual'] and not d['paper']:
            return empty('可用預算不足或未取得餘額，未送收購通知。')
        log('先查 Steam 買單及月成交量…')
        active={x['name'] for x in d['actual']+d['paper'] if not complete(x)}
        if time.time()-self.lastmarket>600 and not getattr(self,'market_busy',False):
            self.market_busy=True
            def refresh():
                try:
                    self.market=backup();self.lastmarket=time.time()
                    events.put(('catalog',self.market))
                except Exception as e:log('外站比價未更新 '+reason(e))
                finally:self.market_busy=False
            threading.Thread(target=refresh,daemon=True).start()
            def batch():
                try:universe(self)
                except Exception:log('批量參考價暫時無法取得，仍會逐款核價')
            threading.Thread(target=batch,daemon=True).start()
        market=self.market if time.time()-self.lastmarket<=1800 else {}
        tasks=queue.Queue();seen=set();issues=[];failed=set()
        def gather():
            while True:
                n=tasks.get()
                if n is None or stop.is_set():return
                if not maxusd or self.block or self.until>time.time():return
                cache=self.offers.get(n)
                if cache and time.time()-cache[0]<90 and cache[1]>=maxusd:
                    rows=cache[2]
                else:
                    if time.monotonic()-started>28 and seen:
                        issues.append('時間到，先顯示完成的比價。');return
                    delay=self.next_float-time.monotonic()
                    if delay>0 and stop.wait(delay):return
                    self.next_float=time.monotonic()+2
                    try:
                        log('比對含費買價 · '+n)
                        params=dict(type='buy_now',market_hash_name=n,sort_by='lowest_price',min_price=1,max_price=maxusd,limit=50)
                        res=fetch('https://csfloat.com/api/v1/listings?'+parse.urlencode(params),key=c['key'])
                        rows=list(offers(res['data'] if isinstance(res,dict) else res))
                        self.offers[n]=(time.time(),maxusd,rows)
                    except Exception as e:
                        code=getattr(e,'code',0);failed.add(n)
                        if code in (401,403):
                            self.block=True;issues.append('CSFloat '+reason(e)+'，請檢查平台連線。');return
                        if code==429:
                            try:delay=int(e.headers['Retry-After'])
                            except Exception:delay=3600
                            self.until=time.time()+max(60,delay);issues.append('CSFloat 限流，稍後再查。');return
                        issues.append('CSFloat '+reason(e)+'，跳過一款。')
                        if len(failed)>=2:return
                        continue
                seen.add(n)
                for name,val in rows:
                    ident=val[2]
                    if name!=n or not ident.isascii() or not ident.isdigit() or round(val[0]*100)>maxusd:continue
                    if ident in owners and owners[ident]!=n:continue
                    owners[ident]=n;lots.setdefault(n,{})[ident]=val[0]
                    if n not in live or val[0]<live[n][0]:live[n]=val
                if n in live:
                    log(f'已比價 {len(live)} 款｜{n} 每件含費約 NT${live[n][0]*fx*(1+c["entry"]/100):.2f}')
        def worker():
            try:gather()
            except Exception as e:issues.append('CSFloat 查詢失敗 '+reason(e))
        lane=threading.Thread(target=worker,daemon=True);lane.start()
        try:names,flow,issue=free_scan(self,c,active,fx,started,tasks.put)
        finally:tasks.put(None);lane.join()
        if stop.is_set():return
        if not flow:return empty(issue or '沒有有效 Steam 成交和求購資料，不推薦。')
        viable=[n for n in names if eligible(n) and not risk(flow[n][0],c['metrics'][n],cfg)]
        market=self.market if time.time()-self.lastmarket<=1800 else {}
        if self.until>time.time() and not issues:issues.append('CSFloat 限流中')
        if self.block and not issues:issues.append('CSFloat 拒絕存取，請檢查平台連線。')
        if not maxusd:issues.append('CSFloat 無可用預算。')
        problem=' '.join(dict.fromkeys(issues))
        if preview:problem+=' 未確認餘額，僅供比價。'
        self.offers={n:x for n,x in self.offers.items() if time.time()-x[0]<90}
        for n in viable:
            if n in market and time.time()-self.lastmarket<600 and c['money'][4]:
                c.setdefault('extra',{}).setdefault(n,{}).setdefault('Market.CSGO',(market[n]*fx*(1+cfg['marketfee']/100),1,self.lastmarket))
        for n in c.get('extra',{}):
            if eligible(n):lots.setdefault(n,{})

        if issue:problem+=' '+issue
        if not fx:problem+=' 缺台幣匯率。'

        picks=rank(lots,flow,fx,c)
        if cfg['paper'] and d['last']!=day and not self.block and not issues:
            virtual=dict(c,capital=c['capital'],available=max(0,c['capital']-sum(x['cost'] for x in d['paper'])),actual=d['paper'],blocked={},extra={})
            simulate(d,flow,rank(lots,flow,fx,virtual),time.time(),day,c['capital'])
        for x in d['actual']:
            if not complete(x) and time.time()>=x['unlock'] and not x.get('notified') and c['hooks'][1]:
                if post(c,1,f"預估已解鎖｜{x['name']} 剩 {x['qty']-x['sold']} 件。請核對可出售時間和實收。 <{steamurl(x['name'])}>"):x['notified']=True
        for r in picks:
            n=r['name'];key=r['venue']+' '+n
            price=r['units'][0][0];prev=d['quotes'].get(key)
            if prev and 0<time.time()-prev[0]<86400 and price<=prev[1]*.9 and c['hooks'][3]:
                alert(3,'dip'+key,f'低價異動｜{key} 含費 {prev[1]/100:.2f} → {price/100:.2f}，{r["why"]}。先確認是否跌價。')
            d['quotes'][key]=[time.time(),price]
        persist(d)
        for n in flow:
            why=risk(flow[n][0],c.get('metrics',{}).get(n),cfg)
            if why:c.setdefault('blocked',{})[n]=why
        for n in viable:
            if n not in live and not c.get('extra',{}).get(n):c.setdefault('blocked',{}).setdefault(n,'沒有預算內掛單' if n in seen else '未取得買價')
        events.put(('blocked',c.get('blocked',{})))
        if not flow and not issue:problem+=' 查不到有效 Steam 買單和成交紀錄。'
        if not picks:
            why='沒有符合成交量和穩定度的商品' if not viable else '沒取得預算內的第三方掛單' if not live else '整輪差額太小' if '整輪每日差額不足' in c['blocked'].values() else '扣費後價差或可買數量不足'
            problem+=f'｜查到 {len(flow)} 款，{len(viable)} 款好賣，{len(live)} 款有買價。{why}。'
        problem+=f' 本輪耗時 {time.monotonic()-started:.1f} 秒。'
        events.put(('flow',flow))
        events.put(('data',(market,live,fx,picks,len(live),problem)))
        lines=[f'第三方 → Steam 錢包｜掃描 {len(live)} 種，Steam 資料 {len(flow)} 種。差額非現金。',problem[:180]]
        if not picks:lines.append('本輪沒有符合條件的商品。')
        elif not cfg.get('cashrate'):lines.append('未填換現比例，以下只比較錢包金額，沒有確認現金利潤。')
        else:lines.append(f"按 {cfg['cashrate']:g}% 換回，估計現金淨差額 {sum(r['profit'] for r in picks):+.2f} 元。")
        for r in picks:
            n=r['name'];q=len(r['units']);green=r['tone']=='綠'
            line=f"{'🟢' if green else '🟡'} {display(n)[:44]} ×{q} 差額 +{r['gain']:.2f} ({r['roi']:+.1%}) 週銷{sum(r['days'])}｜估 {r['cycle']:g} 天"
            if not r['rate']:line=line.replace('🟢','🔎')+f"｜保本需換回 {math.ceil(1000*r['cost']/r['net'])/10:.1f}%"
            else:line+=f"｜現金估 {r['profit']:+.2f}"
            lines.append(line)
            if green and c['rules'] and n in c['names']:
                limit=c['rules'][c['names'].index(n)][0]
                if limit and max(u[0] for u in r['units'])>limit*100:continue
            if green:
                link=' <https://csfloat.com/item/'+r['units'][0][2]+'>' if r['venue']=='CSFloat' else '' 
                note=f"現金估 {r['profit']:+.2f} 元（換回 {r['rate']:g}%）" if r['rate'] else f"僅供比價，保本至少換回 {math.ceil(1000*r['cost']/r['net'])/10:.1f}%"
                alert(0,'steam:'+n+str(price),f"【{r['venue']}｜{note}】{display(n)} / {n} ×{q}，含費 NT${r['cost']:.2f} → Steam 錢包估 NT${r['net']:.2f}，差額 {r['gain']:+.2f} ({r['roi']:+.1%})。7 天 {sum(r['days'])} 件，30 天 {r['metrics']['volume']} 件。以 {r['cycle']} 天估每日錢包差額 {r['gain']/r['cycle']:.2f} 元｜跌 10% 差額 {r['stress'][0]:+.2f}。未下單。\n<{steamurl(n)}>{link}")
        if c.get('summary',True):
            digest(c,'\n'.join(lines))
        if issues and c['hooks'][3]:alert(3,'source:'+issues[0],issues[0])
        for i,n in enumerate(c['names']):
            if n in live:
                usd=live[n][0]
                if eligible(n) and n in self.old and abs(usd/self.old[n]-1)>=.05:alert(3,n+'r',n+' 掛價變動超過 5%')
                self.old[n]=usd
                try:
                    with (folder/'quotes-v2.csv').open('a',encoding='utf-8-sig',newline='') as f:
                        csv.writer(f).writerow([now().isoformat(),'CSFloat',("'"+n if n[:1] in "=+-@" else n),usd,fx or ''])
                except OSError:log('報價紀錄寫入失敗')
            cost=c['rules'][i][1]
            if eligible(n) and cost and n in flow and not risk(flow[n][0],c.get('metrics',{}).get(n),cfg):
                days,bids,t,src=flow[n]
                if bids and sum(days)>=70 and sum(x>0 for x in days)>=6 and days[-1]>=5 and bids[0][0]>=cost*1.1:
                    alert(1,n+'s',f'{n} 單件 Steam 錢包估收 NT${bids[0][0]:.2f}。請核對可出售日期和實收。 <{steamurl(n)}>')
wear={'Field-Tested':'久經 FT','Minimal Wear':'略磨 MW','Factory New':'嶄新 FN','Well-Worn':'破損 WW','Battle-Scarred':'戰痕 BS'}
base=[n.split(' (')[0] for n in items]+['AK-47 | Ice Coaled','AK-47 | The Empress','AK-47 | Legion of Anubis','AWP | Fever Dream','AWP | Neo-Noir','AWP | Mortis','M4A1-S | Decimator','M4A1-S | Nightmare','M4A4 | The Emperor','USP-S | Cortex','USP-S | Cyrex','Desert Eagle | Mecha Industries','Glock-18 | Water Elemental']
catalog0=[f'{b} ({w})' for w in wear for b in base]+['AK-47 | Redline (Field-Tested)','Revolution Case','Recoil Case','Kilowatt Case','Fracture Case','Dreams & Nightmares Case']
defaults=catalog0[-5:]
import uuid,concurrent.futures as futures
BUY='https://csfloat.com/api/v1/listings/buy'
def sell_url(x,at):
    q=x['qty']-x['sold']
    if q<=0 or at<x['unlock'] or x.get('sim'):raise ValueError('未解鎖或已售完')
    return 'https://steamcommunity.com/market/multisell?'+parse.urlencode({'appid':730,'contextid':2,'items[0]':x['name'],'qty[0]':q})
def preflight(r,c,fx):
    if not c.get('tradeEnabled') or not c.get('key') or r['venue']!='CSFloat' or not r['rate'] or r['tone']!='綠':raise ValueError('請確認換現比例、平台和金鑰')
    if abs(time.time()-r['t'])>600:raise ValueError('報價過期，請重查')
    n=r['name']; ids=[u[2] for u in r['units']]
    if not 0<len(ids)<=50 or len(set(ids))!=len(ids) or not all(re.fullmatch('[0-9]{1,22}',i) for i in ids):raise ValueError('掛單編號有誤')
    params=dict(type='buy_now',market_hash_name=n,sort_by='lowest_price',limit=50)
    rows=fetch('https://csfloat.com/api/v1/listings?'+parse.urlencode(params),key=c['key'])
    prices={i:round(p*100) for name,(p,_,i) in offers(rows['data'] if isinstance(rows,dict) else rows) if name==n}
    if any(i not in prices or math.ceil(prices[i]*fx*(1+c['entry']/100)-1e-8)!=a for a,b,i in r['units']):raise ValueError('掛單已變動，請重查')
    total=sum(prices[i] for i in ids)
    u=fetch('https://csfloat.com/api/v1/me',key=c['key'])['user']
    if u.get('currency','USD')!='USD' or type(u.get('balance'))!=int or not 0<total<=u['balance']:raise ValueError('無法確認美元餘額或餘額不足')
    if total!=r['usd_cents']:raise ValueError('美元總價已變動')
    spent=sum(a for a,b,i in r['units'])/100
    settings={**policy(),**c.get('cfg',{})}
    held=[x for x in ledger()['actual'] if not complete(x)]
    remain=lambda x:x['cost']*(x['qty']-x['sold'])/x['qty']
    if spent!=r['cost'] or spent+sum(map(remain,held))>c['capital']*(1-settings['reserve']/100)+1e-6 or spent+sum(remain(x) for x in held if x['name']==n)>c['capital']*settings['share']/100+1e-6:raise ValueError('超過目前預算')
    return dict(contract_ids=ids,total_price=total)
def send_order(ticket,key,name,cost):
    # Exclusive per-installation journal. Never replay a mutation after an ambiguous response.
    path=folder/'pending6.json'
    record=dict(name=name,cost=cost,order=ticket,time=time.time(),state='送單結果待查')
    with path.open('x',encoding='utf8') as f:
        json.dump(record,f);f.flush();os.fsync(f.fileno())
    try:
        res=fetch(BUY,ticket,key)
        if isinstance(res,dict) and res.get('success') is True:record['state']='平台接受請求，請核對交付'
        elif isinstance(res,dict) and res.get('success') is False:record['state']='平台拒絕，請核對訂單'
    except Exception as e:record['state']='請先查平台訂單，勿重送 '+reason(e)
    writefile(path,record)
    return record['state']
def bulk(url):
    with request.build_opener(NoRedirect).open(url,timeout=7) as h:
        import io
        data=io.BytesIO(h.read(12000000))
        if data.getvalue()[:2]==b'\x1f\x8b':data=gzip.GzipFile(fileobj=data)
        return json.loads(data.read(24000000))
zh={};pictures={}
def traditional(s):
    if os.name=='nt':
        dst=ctypes.create_unicode_buffer(len(s)*3+12)
        if ctypes.windll.kernel32.LCMapStringW(0x804,0x04000000,s,-1,dst,len(dst)):s=dst.value
    return s.replace('掛件','吊飾').replace('印花','貼紙').replace('胶囊','膠囊')
def metadata():
    path=folder/'names6.json'
    if path.exists():
        data=rt.read(path,{})
        if data:
            zh.update(data.get('names',{}));pictures.update(data.get('images',{}))
            events.put(('names',None))
            if time.time()-path.stat().st_mtime<7*DAY:return
    for k in ('crates','stickers','graffiti','keychains','music_kits','patches'):
        try:
            for i in bulk('https://raw.githubusercontent.com/ByMykel/CSGO-API/main/public/api/zh-CN/'+k+'.json'):
                n=i.get('market_hash_name');url=i.get('image','')
                if not n or not eligible(n):continue
                zh[n]=traditional(i['name'])
                if isinstance(url,str) and re.fullmatch(r'https://(?:community[.]akamai[.]steamstatic[.]com|community[.]fastly[.]steamstatic[.]com)/economy/image/[A-Za-z0-9_-]+',url):pictures[n]=url
            events.put(('names',None))
        except Exception:continue
    if zh:writefile(path,dict(names=zh,images=pictures))
def universe(session):
    stats=bulk('https://prices.csgotrader.app/latest/steam.json')
    session.refs={n:v['last_24h'] for n,v in stats.items() if eligible(n) and isinstance(v,dict) and type(v.get('last_24h')) in (float,int) and 0<v['last_24h']<1e6}
    session.ref_time=time.time()
    events.put(('refs',session.refs))
def display(n):
    if n in zh:return zh[n]
    for w,k in wear.items():
        if n.endswith(' ('+w+')'):return n[:-(len(w)+3)]+' · '+k
    for a,b in [('Sticker | ','貼紙｜'),('Charm | ','吊飾｜'),('Patch | ','布章｜'),('Sealed Graffiti | ','密封塗鴉｜'),('Music Kit | ','音樂盒｜'),('Souvenir Package','紀念包'),('Sticker Capsule','貼紙膠囊'),(' Capsule',' 膠囊'),(' Case',' 武器箱'),('(Holo)','（全息）'),('(Foil)','（閃亮）'),('(Gold)','（黃金）'),('Revolution ','革命 '),('Recoil ','反衝 '),('Kilowatt ','千瓦 '),('Dreams & Nightmares ','夢境與夢魘 '),('Fracture ','裂痕 ')]:n=n.replace(a,b)
    return n
def match(n,q):
    text=(n+' '+display(n)).casefold()
    return all(x in text for x in q.casefold().split())
def number(s):
    x=float(s or 0)
    if not math.isfinite(x) or x<0:raise ValueError()
    return x
def writefile(p,data,secure=False):
    b=json.dumps(data,ensure_ascii=False).encode()
    tmp=p.with_suffix('.tmp')
    tmp.write_bytes(protect(b) if secure else b)
    if (protect(tmp.read_bytes(),True) if secure else tmp.read_bytes())!=b:raise OSError()
    tmp.replace(p)
def load():
    folder.mkdir(exist_ok=True)
    key='';old={};warnings=[]
    def read(f):return protect((folder/f).read_bytes(),True)
    try:key=read('csfloat.dpapi').decode()
    except FileNotFoundError:pass
    except Exception:warnings.append('無法讀取舊金鑰')
    try:old=json.loads(read('settings.dpapi'))
    except FileNotFoundError:pass
    except Exception:warnings.append('無法讀取舊通知')
    auth=dict(key=key,hooks=[old.get('secret'+str(i),'') for i in range(1,5)],fx=number(old.get('fx')),fee=number(old.get('fee',2)))
    try:auth=json.loads(read('radar3.dpapi'))
    except FileNotFoundError:pass
    except Exception:warnings.append('無法讀取新版連線設定')
    auth.setdefault('summary',True);auth.setdefault('sh','');auth.setdefault('capital',3000)
    auth.setdefault('entry',4.5);auth.setdefault('budget',350);auth.setdefault('sync',True);auth.setdefault('money',['']*5)
    rules={n:[0,0] for n in defaults}
    for i,n in enumerate(items):
        if old.get(str(i)+'0') or old.get(str(i)+'1'):rules[n]=[number(old.get(str(i)+str(j))) for j in range(2)]
    try:
        data=json.loads((folder/'watch3.json').read_text(encoding='utf-8'))
        rules={n:[number(a),number(b)] for n,(a,b) in data.items()}
    except FileNotFoundError:pass
    except Exception:warnings.append('清單讀取失敗，暫用預設')
    return auth,rules,warnings

def plain(picks,err,cap):
    if picks:
        spent=sum(x['cost'] for x in picks)
        wallet=sum(x['net'] for x in picks)
        days=max(x['cycle'] for x in picks)
        profit=sum(x['profit'] for x in picks)
        if picks[0]['rate']:
            return f'有 {len(picks)} 款值得核價',f"共花 NT${spent:,.2f}，按 {picks[0]['rate']:g}% 換回，估計可多拿 NT${profit:,.2f}。{days} 天平均每天 NT${profit/days:,.2f}。"
        return f'有 {len(picks)} 款錢包價差，現金利潤未知',f'估 {days:g} 天，共花 NT${spent:,.2f}，Steam 估收 NT${wallet:,.2f}。至少要換回 {math.ceil(1000*spent/wallet)/10:.1f}% 才保本。'
    if 'HTTP 403' in err or 'HTTP 401' in err:
        return 'CSFloat 拒絕查價' if 'CSFloat' in err else 'Steam 拒絕查價', '請看「紀錄」確認來源。其他平台只供比價。'
    if '未確認餘額' in err:return '可以查價，還不能確認預算','按「填餘額」輸入第三方平台實際可用的台幣金額。'
    if '通過 ' in err and '查第三方' in err:return '正在比價',err
    if '缺報價' in err and '這輪先不買' not in err:return '行情暫時讀不到','這輪先跳過，不會使用舊價格。'
    if any(k in err for k in ['可用預算不足','請先填 CSFloat','無可用預算']):return '先確認可用餘額','按「設定 → 填餘額」輸入可用金額，這輪不會買入。'
    if any(k in err for k in ['查詢失敗','限流','連線','拒絕','缺台幣','暫停','沒有有效','HTTP','無法','中止']):return '這輪沒查完','沒有可靠的最新價格，先不買。原因可看「紀錄」。'
    if '｜查到' in err:return '這輪先不買',err.split('｜')[-1]
    if err:return '這輪先不買','沒有找到在預算內、好賣又有足夠價差的商品。'
    return '想用多少錢？',f'目前預算 NT${cap:,.0f}。選好金額就會開始查價，不會自動扣款。'
def main():
    root=Tk();root.title('慧嫝  /  CS2 Radar '+APP_VERSION)
    root.geometry('%dx%d'%(min(1140,root.winfo_screenwidth()-40),min(790,root.winfo_screenheight()-90)))
    root.minsize(825,545)
    root.option_add('*Font','{Microsoft JhengHei UI} 10')
    style=ttk.Style()
    style.theme_use('clam')
    bg='#101720';ink='#edf3fa';green='#6ee6c0';layer='#1a2533';dim='#a6b8cc'
    style.configure('.',background=bg,foreground=ink,font=('Microsoft JhengHei UI',10))
    style.configure('TButton',padding=(10,7),background='#253346',borderwidth=0)
    style.map('TButton',background=[('active','#344b62')])
    style.configure('Go.TButton',foreground=bg,background=green)
    style.map('Go.TButton',background=[('active','#94fadc')])
    style.configure('TEntry',fieldbackground=layer,foreground=ink,insertcolor=ink,padding=5)
    style.configure('TCombobox',fieldbackground=layer,background=layer,foreground=ink,arrowcolor=ink,padding=4)
    style.map('TCombobox',fieldbackground=[('readonly',layer)],foreground=[('readonly',ink)])
    style.configure('Treeview',rowheight=36,background=bg,fieldbackground=bg,borderwidth=0)
    style.configure('Treeview.Heading',background='#253346',padding=7,foreground=dim)
    style.map('Treeview.Heading',background=[('active','#253346')])
    style.map('Treeview',background=[('selected','#205562')],foreground=[('selected','white')])
    auth,rules,warnings=load()
    cfg=saved_policy(rt.read(folder/'strategy5.json',{}));extra={};blocked={}
    headline=StringVar();verdict=StringVar();explain=StringVar();budget_buttons={}
    pool=set(catalog0);live={};market={};picks=[];fx=0;bal=None;page=0;mode='top';session=Session();cancel=threading.Event()
    busy=False;auto=False;timer=None
    def bar(parent):
        b=ttk.Frame(parent);b.pack(fill='x',pady=5);return b
    def btn(parent,label,fn,go=False):
        b=ttk.Button(parent,text=label,command=fn,style='Go.TButton' if go else 'TButton')
        b.pack(side='left',padx=3);return b
    def popup(title):
        w=tk.Toplevel(root);w.title(title);w.transient(root);w.configure(bg=bg,padx=15,pady=12);w.grab_set();return w
    def msg(s):status.set(s);log(s)
    prefs=rt.options()
    tray_ready=False;pending=None;checking=False;exitcode=0
    updateinfo=StringVar(value='未連接更新來源' if not prefs['repo'] else '等待檢查更新')
    def show():
        root.deiconify();root.lift()
    def close(code=0):
        nonlocal exitcode
        if trading:return msg('核價或送單中，請稍候。')
        exitcode=code;cancel.set();root.destroy()
    def hide():
        if tray_ready:root.withdraw()
        else:root.iconify()
    def minimize(e):
        if e.widget==root and tray_ready and root.state()=='iconic':root.after_idle(root.withdraw)
    def changes():
        nonlocal checking
        if not prefs['repo']:updateinfo.set('自動更新未連接，請先儲存 GitHub 網址');return
        if checking or pending:return
        checking=True;updateinfo.set('檢查更新中')
        snapshot=prefs.copy()
        def task():
            try:
                record=rt.check(snapshot,APP_VERSION)
                result='已是最新版本' if not record else '已驗證 '+record['v']+'，閒置時重開'
            except Exception as ex:
                record=None;result='未更新 • '+(str(ex) if type(ex)==ValueError else reason(ex))
            events.put(('upgrade',(record,result,snapshot)))
        threading.Thread(target=task,daemon=True).start()
    def preferences():
        w=popup('偏好設定  /  '+APP_VERSION)
        ttk.Label(w,text='啟動與背景監控',font=('Microsoft JhengHei UI',13,'bold')).pack(anchor='w')
        startup=tk.BooleanVar(value=prefs.get('startup',False));monitor=tk.BooleanVar(value=prefs['monitor'])
        ttk.Checkbutton(w,text='登入 Windows 後啟動至系統匣',variable=startup).pack(anchor='w',pady=5)
        ttk.Checkbutton(w,text='啟動後自動掃描，完成後依風險偏好設定間隔再掃描',variable=monitor).pack(anchor='w')
        ttk.Label(w,text='GitHub 公開儲存庫網址（可留空）').pack(anchor='w',pady=(18,4))
        e=ttk.Entry(w,width=57);e.pack()
        if prefs['repo']:e.insert(0,'https://github.com/'+prefs['repo'])
        ttk.Label(w,text='僅填自己信任的發佈者。連接後會自動執行該來源的新版程式。\n清空網址並儲存可停用。',foreground=dim).pack(anchor='w',pady=8)
        ttk.Label(w,textvariable=updateinfo,wraplength=450).pack(anchor='w')
        def savepref():
            nonlocal pending
            name=e.get().strip();uid=0
            try:
                if name:
                    name=rt.repo(name)
                    if name==prefs['repo']:uid=prefs['id']
                    else:
                        if not messagebox.askyesno('信任軟體發佈者',f'允許 {name} 的新版程式在這台電腦執行並存取雷達的本機資料嗎？',parent=w):return
                        uid=rt.identity(name)
                if startup.get()!=prefs.get('startup',False):rt.shortcut('Startup',startup.get())
                new=dict(repo=name,id=uid,startup=startup.get(),monitor=monitor.get())
                rt.save(rt.prefs,new)
            except Exception as ex:
                messagebox.showerror('未完成','請檢查 GitHub 網址、連線或 Windows 捷徑。 '+reason(ex),parent=w);return
            if name!=prefs['repo']:pending=None
            prefs.update(new);w.destroy()
            if not name:updateinfo.set('未連接更新來源')
            else:changes()
            msg('已儲存。啟動選項下次開啟生效。')
        line=bar(w);btn(line,'儲存',savepref,True);btn(line,'檢查目前來源',changes);btn(line,'結束雷達',close)
    def desktop_event(x):
        nonlocal tray_ready
        if x=='ready':
            tray_ready=True
            if '--tray' in sys.argv and root.grab_current() is None:root.withdraw()
        elif x=='failed':
            tray_ready=False;show();log('系統匣無法啟動，已保留視窗。')
        elif x=='open':show()
        elif x=='quit':close()
    def root_exists():
        try:return root.winfo_exists()
        except tk.TclError:return False
    def desktop_tick():
        nonlocal checking,pending
        while not desktop_events.empty():
            desktop_event(desktop_events.get())
            if not root_exists():return
        flag=rt.app/'show'
        if flag.exists():flag.unlink(missing_ok=True);show()
        if pending and not trading and not busy and root.grab_current() is None and len([w for w in root.winfo_children() if isinstance(w,tk.Toplevel)])==0:
            try:
                rt.save(rt.app/'pending.json',pending)
            except OSError:
                pending=None;updateinfo.set('寫入更新失敗，保留原版。')
            else:close(42);return
        root.after(700,desktop_tick)
    desktop_events=queue.Queue()
    def form(title,fields,save):
        z=popup(title);entries=[]
        grid=ttk.Frame(z);grid.pack()
        for idx,(label,val) in enumerate(fields):
            line=ttk.Frame(grid);line.grid(row=idx%8,column=idx//8,padx=6,pady=3,sticky='ew')
            ttk.Label(line,text=label,width=25).pack(side='left')
            e=ttk.Entry(line,width=10 if len(fields)>8 else 32);e.insert(0,str(val));e.pack(side='right');entries.append(e)
        def submit():
            if busy or trading:return messagebox.showinfo('掃描中','請先停止掃描，等這輪結束再儲存。',parent=z)
            try:save(*[e.get().strip() for e in entries])
            except Exception as err:return messagebox.showerror('未儲存','請檢查數值、日期、剩餘件數與解鎖時間。'+reason(err),parent=z)
            z.destroy();overview();msg('已儲存。新設定和庫存會在下次掃描套用。')
        btn(bar(z),'確認儲存',submit,True)
    def cash_settings():
        def save(value):
            x=number(value)
            if not 0<=x<=100:raise ValueError()
            writefile(folder/'strategy5.json',dict(cfg,cashrate=x));cfg['cashrate']=x
            picks.clear();blocked.clear();flow.clear();issue.set('');render()
        form('每 100 元 Steam 餘額，扣完全部費用可換回幾元？不確定請留空',[('實際可換回的台幣',cfg.get('cashrate') or '')],save)
    def small():
        if busy or trading:return msg('請等查價或訂單核對完成。')
        if not messagebox.askyesno('小額模式','整批估差至少 NT$1、至少 6%，取消每日差額下限。保留預算、成交量與跌價檢查。未填換現比例時只比錢包價差。套用並查價？',parent=root):return
        new=dict(cfg,objective=6,minimum=1,daily=0,profile6='small')
        try:writefile(folder/'strategy5.json',new)
        except OSError:return msg('設定儲存失敗，保留原門檻。')
        cfg.update(new);picks.clear();blocked.clear();quickscan(auth['capital'])
    def configure():
        labels=['保留現金 %（0–90）','單款上限 %（1–100）','最多占日銷 %（1–10）','最低預估差額 %','最低整批差額 NT$','每三千本金日差額 NT$','批量最低日銷（至少 10）','Market.CSGO 額外費 %','掃描間隔分鐘（15–180）','每天模擬一次（1 開 0 關）','依實績調權重（1 開 0 關）','另等入帳天數（0–60）','最低月成交量','最低日成交量']
        def save(*vals):
            p=dict(cfg,profile6='custom',**dict(zip(policy(),map(number,vals))))
            if not (0<=p['waitdays']<=60 and p['monthly']>=1 and p['velocity']>=1 and p['reserve']<=90 and 1<=p['share']<=100 and 1<=p['participation']<=10 and p['bulk']>=10 and 15<=p['interval']<=180 and p['paper'] in (0,1) and p['adapt'] in (0,1)):raise ValueError()
            writefile(folder/'strategy5.json',p);cfg.update(p);picks.clear();render()
        form('風險偏好',[(l,int(cfg[k]) if type(cfg[k])==bool else cfg[k]) for l,k in zip(labels,policy())],save)
    def overview():
        try:d=ledger()
        except Exception:headline.set('帳本無法讀取，請先備份 ledger5.json，已暫停推薦。');return
        a=d['actual'];used=sum(x['cost']*(1-x['sold']/x['qty']) for x in a)
        booked=sum(x['cash']-x['cost'] for x in a if 'cash' in x and moment(x['closed'])[:10]==moment(time.time())[:10])
        greenrows=[r for r in picks if r['tone']=='綠' and r['rate']]
        headline.set(f"實倉成本 {used:,.2f}（占本金 {used/max(1,auth['capital']):.0%}）   今日現金淨損益 {booked:+,.2f}   綠燈試算 {sum(r['cost'] for r in greenrows):,.2f} → Steam {sum(r['net'] for r in greenrows):,.2f}")
    def home():
        d=ledger();a=d['actual'];w=popup('首頁｜金額均為 NT$')
        values=[bal[0]*fx if i==0 and bal and fx else number(x) if x else None for i,x in enumerate(auth['money'])]
        cash=sum(values[i] or 0 for i in (0,3,4));stock=sum(x['cost']*(1-x['sold']/x['qty']) for x in a)
        label='部分平台未填' if any(values[i] is None for i in (0,3,4)) else '請先更新餘額'
        for line in [headline.get(),'   '.join(k+' '+v.get() for k,v in zip(labels,money)),f'第三方可用合計 {cash:.2f}（{label}）＋未賣庫存成本 {stock:.2f} ＝ {cash+stock:.2f}',
                'Steam 錢包另列，不能當作下一輪本金。手填餘額需自行更新。',
                f"累計已回收現金淨損益 {sum(x['cash']-x['cost'] for x in a if 'cash' in x):+.2f} ｜ 尚待換回現金 {sum(complete(x) and 'cash' not in x for x in a)} 批",
                '實際出售紀錄（Steam 錢包）',results(a),'模擬紀錄（獨立本金 3,000）',results(d['paper'])]:
            ttk.Label(w,text=line,wraplength=650).pack(anchor='w',pady=6)
        btn(bar(w),'回到雷達',w.destroy)
    def register(n='',r=None):
        def save(name,q,cost,start,v,estimate):
            q=int(q);cost=number(cost);t=dt.datetime.strptime(start,'%Y-%m-%d %H:%M').replace(tzinfo=zone).timestamp()
            if not name or not 0<q<=1000000 or not cost or t>time.time() or not v:raise ValueError()
            d=ledger();d['actual'].append(lot(name,q,cost,t,v,number(estimate) or cost));persist(d);picks.clear();render()
        form('登記已買入｜只記帳，不下單',[('Steam 完整英文品名',n),('實收件數',len(r['units']) if r else 1),('整批含費成本 NT$',r['cost'] if r else ''),('收到時間（台灣）',moment(time.time())),('買入平台',r['venue'] if r else 'CSFloat'),('原估整批錢包實收',r['net'] if r else '')],save)
    def comparison(n):
        def save(v,cost,q):
            p=number(cost);q=int(q)
            if v not in ('8591','Market.CSGO') or q<1 or not p:raise ValueError()
            extra.setdefault(n,{})[v]=(p,q,time.time())
            if n not in rules:commit({**rules,n:[0,0]})
        form('確認外站報價｜限 30 分鐘，下輪比價',[('平台填 8591 或 Market.CSGO','8591'),('每件含全部費用 NT$',''),('此價格實際件數',1)],save)
    def inventory(sim=False):
        d=ledger();rows=d['paper' if sim else 'actual']
        w=popup('模擬庫存' if sim else '我的庫存與解鎖日曆')
        ttk.Label(w,text='台灣時間｜收到後加 7 天為預估，實際以 Steam 顯示為準。').pack(anchor='w')
        table=ttk.Treeview(w,columns=list('abcdef'),show='headings',height=10)
        for k,title,size in zip('abcdef',['品名','剩餘 / 買入','解鎖時間','整批成本','錢包已收','狀態'],[210,90,155,88,88,120]):
            table.heading(k,text=title);table.column(k,width=size)
        table.pack(fill='both',expand=True)
        for i,x in sorted(enumerate(rows),key=lambda pair:(complete(pair[1]),pair[1]['unlock'])):
            state=f"現金 {realized(x):+.2f}" if 'cash' in x else '已售完' if complete(x) else '待核價' if time.time()>=x['unlock'] else '保護中'
            table.insert('','end',iid=str(i),values=[display(x['name']),f"{x['qty']-x['sold']} / {x['qty']}",moment(x['unlock']),x['cost'],x['received'],state])
        def action(kind):
            if not table.selection():return messagebox.showinfo('提示','請先選一批。',parent=w)
            i=int(table.selection()[0]);x=rows[i]
            if kind=='list':
                try:url=sell_url(x,time.time())
                except ValueError:return messagebox.showinfo('無法上架','尚未解鎖或已售完。',parent=w)
                q=x['qty']-x['sold']
                bids=flow.get(x['name'])
                note='暫無新鮮求購資料，請在 Steam 核價。'
                if bids and abs(time.time()-bids[2])<600:
                    prices=[p for p,v in bids[1][:100] for _ in range(min(q,v,500))][:min(q,500)]
                    if prices:note=f'目前前 {len(prices)} 件錢包預估實收 NT${sum(prices):.2f}。'
                if messagebox.askokcancel('準備出售',f"{display(x['name'])} ×{q}\n{note}\n請在 Steam 核對品名、數量、售價及實收，再確認上架。若不支援批量，請從庫存出售。",parent=w):webbrowser.open(url)
                return
            if kind=='steam':return webbrowser.open(steamurl(x['name']))
            if kind=='sell' and (complete(x) or time.time()<x['unlock']):return messagebox.showinfo('提示','已售完或仍在保護期。',parent=w)
            if kind=='cash' and (not complete(x) or 'cash' in x):return messagebox.showinfo('提示','僅能結算已售完且未回款的批次。',parent=w)
            def save(*vals):
                data=ledger();row=data['actual'][i]
                if row!=x:raise ValueError()
                if kind=='sell':fill(row,int(vals[0]),number(vals[1]),time.time())
                else:row.update(cash=number(vals[0]),closed=time.time())
                persist(data)
            w.destroy()
            if kind=='sell':form('登記已在 Steam 售出',[('本次件數',x['qty']-x['sold']),('本次合計錢包實收','')],save)
            else:form('整批現金回款｜僅填已實際收到的淨額',[('扣提領費後回款（勿扣原本金）','')],save)
        line=bar(w);btn(line,'核對 Steam',lambda:action('steam'))
        if not sim:
            btn(line,'去 Steam 上架',lambda:action('list'),True);btn(line,'Steam 庫存',lambda:webbrowser.open('https://steamcommunity.com/my/inventory/#730'));btn(line,'登記買入',lambda:(w.destroy(),register()))
            btn(line,'登記已售',lambda:action('sell'));btn(line,'登記回款',lambda:action('cash'))
    def cycle():
        w=popup('資金循環｜試算，不計入帳本')
        inputs=[]
        for label,value in [('原始現金支出',auth['capital']),('第一輪 Steam 錢包實收',3900),('換出商品 Steam 單件買價',100),('第三方單件成交價',75),('第三方出售費 %',0),('提款費 %',0),('固定費及匯損 NT$',0),('全程天數（含等待）',16)]:
            line=bar(w);ttk.Label(line,text=label,width=28).pack(side='left')
            e=ttk.Entry(line);e.insert(0,str(value));e.pack(side='left');inputs.append(e)
        out=StringVar();ttk.Label(w,textvariable=out,wraplength=480,foreground=green).pack()
        def calc():
            try:out.set(loopcalc(*[number(e.get()) for e in inputs]))
            except Exception:out.set('請檢查單價、費率、本金與天數。')
        btn(bar(w),'重新試算',calc,True);calc()
    def report():
        d=ledger();w=popup('策略回測｜僅使用本機保存的每日候選與後續買單')
        box=Text(w,width=85,height=20,bg=bg,fg=ink,wrap='word',padx=14,pady=12);box.pack(fill='both',expand=True)
        a=d['paper'];frames=d['history']
        text=f"已存 {len(frames)} 個交易日｜每日首輪有效資料｜{'開啟' if cfg['paper'] else '暫停'}\n模擬剩餘現金 {auth['capital']-sum(x['cost'] for x in a):.2f}，錢包已收 {sum(x['received'] for x in a):.2f}，未售完 {sum(not complete(x) for x in a)} 批。\n{results(a)}\n"
        for p in [10,15,20,25]:
            replayed=replay(frames,p)
            text+=f"\n差額至少 {p}%｜入場 {len(replayed)} 批\n{results(replayed)}\n"
        text+='\n只回放當日已入選商品。保護期滿後用下一次有效買單估值，未售完不計勝率。模擬不會把錢包再當本金。\n歷史實單校正（同款至少五批，模擬不參與）\n'
        for n in sorted(set(x['name'] for x in d['actual'])):text+=f"{n}  ×{weights(d['actual'],n):.2f}\n"
        box.insert('end',text);box.configure(state='disabled')
        btn(bar(w),'查看模擬庫存',lambda:(w.destroy(),inventory(True)))
    def settings():
        if busy or trading:return msg("請先按停止並等待本輪結束。")
        w=popup('設定  /  只需儲存一次')
        ttk.Label(w,text='只保存在這個 Windows 帳戶。空白欄位保持原設定。').pack(anchor='w')
        fields=[]
        for i,(label,initial) in enumerate(zip(['CSFloat 金鑰']+channels+['美元換台幣','整輪上限 NT$','入金預留 %','單件上限 NT$'],[auth['key']]+auth['hooks']+[auth['fx'],auth['capital'],auth['entry'],auth['budget']])):
            row=bar(w);ttk.Label(row,text=label,width=15).pack(side='left')
            e=ttk.Entry(row,width=34,show='*' if i<5 else '')
            e.pack(side='left');fields.append(e)
            if i<5:
                ttk.Label(row,text='已存' if initial else '未填',width=6).pack(side='left')
                def paste(e=e):
                    try:x=root.clipboard_get().strip()
                    except tk.TclError:return
                    e.delete(0,'end');e.insert(0,x)
                btn(row,'貼上',paste)
            else:e.insert(0,str(initial))
        ttk.Label(w,text='匯率填 0 自動更新。要移除金鑰或通知網址，在對應欄位輸入 - 。').pack(anchor='w')
        trade=tk.BooleanVar(value=auth.get('tradeEnabled',False))
        ttk.Checkbutton(w,text='允許 CSFloat 真實買入（非官方介面，每筆先確認）',variable=trade).pack(anchor='w')
        sync=tk.BooleanVar(value=auth['sync'])
        ttk.Checkbutton(w,text='更新時嘗試讀取 CSFloat 餘額',variable=sync).pack(anchor='w')
        summary=tk.BooleanVar(value=auth['summary'])
        ttk.Checkbutton(w,text='啟動及每輪結束都傳摘要（含沒找到商品）',variable=summary).pack(anchor='w')
        def save():
            if busy or trading:return msg('本輪結束後再儲存。')
            nonlocal auth,bal
            vals=[e.get().strip() for e in fields]
            x=['' if a=='-' else a or b for a,b in zip(vals,[auth['key']]+auth['hooks'])]
            if x[0] and not re.fullmatch('[A-Za-z0-9_-]{20,128}',x[0]):return messagebox.showerror('未儲存','請檢查 CSFloat 金鑰格式。',parent=w)
            if any(u and not valid(u) for u in x[1:]):return messagebox.showerror('未儲存','請檢查 Discord Webhook 網址。',parent=w)
            try:
                if trade.get() and not auth.get('tradeEnabled') and (not x[0] or x[0]==auth['key']):
                    return messagebox.showerror('請換新金鑰','請先撤銷已分享的舊金鑰，在這裡輸入新金鑰並同時勾選買入。',parent=w)
                new=dict(auth,tradeEnabled=bool(trade.get() and x[0]),summary=summary.get(),key=x[0],hooks=x[1:],fx=number(vals[5]),capital=number(vals[6]),entry=number(vals[7]),budget=number(vals[8]),sync=sync.get())
                if not new['capital'] or not new['budget']:raise ValueError()
                writefile(folder/'radar3.dpapi',new,True)
            except Exception as ex:return messagebox.showerror('未儲存','請檢查數值與 Windows 加密。 '+reason(ex),parent=w)
            auth=new;bal=None;picks.clear();session.block=False;session.offers.clear();issue.set('');
            for amount,b in budget_buttons.items():b.configure(style='Go.TButton' if amount==auth['capital'] else 'TButton')
            w.destroy();header();wallet();render();msg('已儲存，下次查詢套用。')
        line=bar(w);btn(line,'儲存設定',save,True)
        btn(line,'測試已存的 Discord',lambda:start('test'))
        btn(line,'匯率來源 ExchangeRate-API',lambda:webbrowser.open('https://www.exchangerate-api.com'))
    def commit(new):
        try:writefile(folder/'watch3.json',new)
        except Exception:messagebox.showerror('儲存失敗','請檢查本機資料夾。');return False
        rules.clear();rules.update(new);render();return True
    def add():
        names=tree.selection()
        if not names:return msg('點選品項後即可加入追蹤。')
        new={**rules}
        for n in names:new.setdefault(n,[0,0])
        if commit(new):msg('已加入追蹤。下次會逐件查詢 CSFloat。')
    def edit(*_):
        if not tree.selection():return msg('先點選想設定的品項。')
        n=tree.selection()[0];w=popup('到價提醒')
        ttk.Label(w,text=display(n)).pack(anchor='w')
        fields=[]
        for name,val in zip(['想買的價格 NT$','已持有成本 NT$'],rules.get(n,[0,0])):
            row=bar(w);ttk.Label(row,text=name,width=19).pack(side='left')
            e=ttk.Entry(row);e.insert(0,str(val or ''));e.pack();fields.append(e)
        btn(bar(w),'核對 Steam 市集',lambda:webbrowser.open(steamurl(n)))
        ttk.Label(w,text='買價限制套用於前三名收購通知。持有成本按每件填，估計高出 10% 提醒。').pack()
        def apply():
            try:vals=[number(e.get().strip()) for e in fields]
            except ValueError:return messagebox.showerror('請修正','請輸入非負數字。',parent=w)
            if commit({**rules,n:vals}):w.destroy();msg('提醒已儲存，下次更新時生效。')
        btn(bar(w),'儲存提醒',apply,True)
    def remove():
        names=tree.selection()
        if not names:return msg('先選取要移除的品項。')
        if messagebox.askyesno('移除追蹤',f'移除 {len(names)} 項及這些品項的提醒設定？'):
            commit({n:v for n,v in rules.items() if n not in names})
    def records():
        w=popup('連線紀錄');v=Text(w,width=85,height=20,wrap='word')
        v.pack(fill='both',expand=True);v.insert('end','\n'.join(history));v.see('end');v.configure(state='disabled')
    def header():
        stats.set('Steam 免費查價  '+'CSFloat 金鑰 '+('已載入' if auth['key'] else '未設定')+'     •     Discord %d/4'%sum(map(bool,auth['hooks'])))
    def wallet():
        for i,v in enumerate(money):
            if i<2 and bal and bal[i]!=None:
                v.set('US$%.2f'%bal[i]+(' ≈ NT$%.0f'%(fx*bal[i]) if fx else ''))
            else:
                amount=auth['money'][i]
                v.set('NT$%s · 手填'%amount if amount else '未取得')
    def funds():
        if busy:return msg('請等本輪結束再修改。')
        w=popup('平台餘額  /  手動紀錄')
        ttk.Label(w,text='填入各平台可用台幣，空白表示未知。CSFloat 查詢成功時優先顯示線上數字。',wraplength=440).pack()
        fields=[]
        for label,value in zip(labels,auth['money']):
            line=bar(w);ttk.Label(line,text=label,width=22).pack(side='left')
            e=ttk.Entry(line);e.insert(0,value);e.pack();fields.append(e)
        def save():
            if busy or trading:return msg('本輪結束後再儲存。')
            try:
                data=[str(round(number(e.get()),2)) if e.get().strip() else '' for e in fields]
                writefile(folder/'radar3.dpapi',dict(auth,money=data),True)
            except Exception:return messagebox.showerror('未儲存','請檢查金額與 Windows 加密。',parent=w)
            auth['money']=data;wallet();picks.clear();render();w.destroy();msg('餘額已儲存，請重新掃描。')
        btn(bar(w),'儲存餘額',save,True)
    journal=folder/'pending6.json'
    trading=False
    def review():
        if trading:return msg('請等待訂單核對完成。')
        if not journal.exists():return msg('沒有待核對的買單。')
        record=rt.read(journal,{})
        if not record:return msg('訂單紀錄損壞，請先核對平台，暫停送單。')
        n=record['name'];q=len(record['order']['contract_ids'])
        z=popup('訂單核對｜未核對前鎖定新買單')
        ttk.Label(z,text=f"{display(n)} ×{q}　預估 NT${record['cost']:.2f}\n{n}\n{record['state']}　{moment(record['time'])}").pack()
        def reconcile(received):
            if busy or trading:return msg('請等本輪結束。')
            if not messagebox.askyesno('核對結果','確認已收到全部商品並登記庫存？' if received else '確認已查過 CSFloat，這筆沒有成交也沒有待處理款項？',parent=z):return
            if received:
                d=ledger();row=lot(n,q,record['cost'],time.time(),'CSFloat',record['cost'])
                row['ticket']=record['order']['contract_ids']
                if not any(x.get('ticket')==row['ticket'] for x in d['actual']):
                    d['actual'].append(row);persist(d)
            journal.rename(folder/('order-'+uuid.uuid4().hex+'.json'))
            z.destroy();picks.clear();render();overview();msg('已核對，請重新查價。')
        line=bar(z);btn(line,'查訂單',lambda:webbrowser.open('https://csfloat.com/profile/trades'))
        btn(line,'已全數收到',lambda:reconcile(True),True);btn(line,'確認未成交',lambda:reconcile(False))
    def buy():
        nonlocal trading
        if busy or trading:return msg('請等本輪核價或訂單完成。')
        if journal.exists():return review()
        sel=tree.selection()
        r=next((x for x in picks if sel and x['name']==sel[0]),None)
        if not r or mode!='top':return msg('請在今日建議選擇一筆通過核價的 CSFloat 商品。')
        if r['venue']!='CSFloat':return msg('外站僅支援核對報價，無法代送訂單。')
        if not r['rate']:return cash_settings()
        if not auth.get('tradeEnabled'):
            messagebox.showinfo('尚未開啟買入','請在平台連線填入新 CSFloat 金鑰並勾選允許逐筆確認。舊金鑰請在平台撤銷。')
            return settings()
        snapshot=dict(auth,cfg=cfg.copy());rate=fx
        trading=True;msg('正在核對每一筆掛單及平台實際餘額…')
        def check():
            try:events.put(('confirm',(r,preflight(r,snapshot,rate),time.time(),snapshot)))
            except Exception as e:events.put(('tradeFail',str(e) if type(e)==ValueError else reason(e)))
        threading.Thread(target=check,daemon=True).start()
    def confirm(payload):
        nonlocal trading
        r,ticket,stamp,snapshot=payload
        n=r['name'];total=ticket['total_price'];q=len(ticket['contract_ids'])
        ok=messagebox.askyesno('真實扣款｜確認買入？',f"CSFloat　{display(n)} ×{q}\n{n}\n扣平台餘額 US${total/100:.2f}，含入金預留估 NT${r['cost']:.2f}\nSteam 錢包估收 NT${r['net']:.2f}，差額 {r['gain']:+.2f}\n按 {r['rate']:g}% 換回估計現金差 {r['profit']:+.2f}，未保證。\n僅執行買入，出售需另行確認。30 秒內有效。",default='no',parent=root)
        if not ok or not 0<=time.time()-stamp<=30 or r not in picks or snapshot!=dict(auth,cfg=cfg.copy()):
            trading=False;return msg('已取消或報價過期，未送單。')
        def send():
            try:result=send_order(ticket,snapshot['key'],n,r['cost'])
            except Exception as e:result='暫停送單，請核對紀錄 '+reason(e)
            events.put(('submitted',result))
        threading.Thread(target=send,daemon=True).start()
    def detail(*_):
        if not tree.selection():return
        n=tree.selection()[0]
        if mode=='watch':return edit()
        w=popup('價格分析')
        price,baseprice,ident=live.get(n,(0,0,''))
        text=display(n)+'\n'+n+'\n'
        for title,val in [('CSFloat 本輪掛價',price),('平台基準價',baseprice),('Market.CSGO 外站掛價',market.get(n))]:
            text+=title+'    '+(f'US${val:.2f}' if val else '未取得')+'\n'
        r=next((r for r in picks if r['name']==n),None)
        if r:
            q=len(r['units'])
            text=f"{display(n)} / {n}\n{r['venue']} 買 {q} 件（含入金預留）NT${r['cost']:.2f}\nSteam 錢包估收 NT${r['net']:.2f}，差額 +{r['gain']:.2f}（{r['roi']:+.1%}）\n"
            text+=f"Steam 近七天逐日成交 {r['days']} 件，資料來源 {r['src']}。\n"
            text+='按各檔求購量配對，預留跌價 5%。錢包不能提現。保護期後請重查。'
            m=r['metrics']
            text+=f"\n{r['venue']}｜{r['why']}｜估計保護期 7 天＋售出 {r['sell']} 天（日銷 1% 情境）\n以 {r['cycle']} 天試算，日均錢包差額 {r['gain']/r['cycle']:.2f} 元，平均差額率 {r['roi']/r['cycle']:+.2%}，歷史權重 ×{r['weight']:.2f}"
            if m:text+=f"\n30 天有 {m['active']} 天成交，共 {m['volume']} 件，日價變異係數 {m['cv']:.1%}，週變動 {m['jump']:+.1%}"
            if r['rate']:text+=f"\n扣費換回 {r['rate']:g}% 時，現金淨差額約 {r['profit']:+.2f} 元。"
            else:text+=f"\n保本至少要換回 {math.ceil(1000*r['cost']/r['net'])/10:.1f}%。現金利潤未知。"
            text+='\n若跌 10% / 20% / 30%，整批差額 '+ ' / '.join(f'{v:+.2f}' for v in r['stress'])
            text+='\n有貨報價（單件含費） '+ '、'.join(f'{v} {p/100:.2f}' for p,v in sorted(r['choices']))
        else:text+=blocked.get(n,'尚未入選，請確認資料和預算。')
        if fx and market.get(n):text+=f"\nMarket.CSGO 參考含費約 {market[n]*fx*(1+cfg['marketfee']/100):.2f}，需自行確認庫存。"

        quote=flow.get(n)
        if quote and quote[1] and abs(time.time()-quote[2])<600:
            net=quote[1][0][0]
            text+=f'\nSteam 首檔每件估收 NT${net:.2f}，可配對 {quote[1][0][1]} 件'
            for venue,cost in [('CSFloat',price*fx*(1+auth['entry']/100)),('Market.CSGO',market.get(n,0)*fx*(1+cfg['marketfee']/100))]+[(v,p) for v,(p,q,t) in extra.get(n,{}).items() if time.time()-t<1800]:
                if cost:text+=f'\n{venue} 含費 {cost:.2f} → 單件錢包差 {net-cost:+.2f}（{net/cost-1:+.1%}）'
        if n in refs and time.time()-session.ref_time<7200:
            text+=f'\nSteam 近 24 小時參考價 NT${refs[n]*fx:.2f}（非買單，未扣費）'
        if n in pictures:btn(bar(w),'查看商品圖片',lambda:webbrowser.open(pictures[n]))
        ttk.Label(w,text=text,wraplength=520,justify='left').pack(anchor='w')
        line=bar(w)
        btn(line,'看 Steam 求購',lambda:webbrowser.open(steamurl(n)))
        if ident.isascii() and ident.isdigit():btn(line,'看 CSFloat',lambda:webbrowser.open('https://csfloat.com/item/'+ident))
        if r:
            def show():
                z=popup('逐件核價（台幣）')
                box=Text(z,width=65,height=14);box.pack()
                for a,b,k in r['units']:
                    box.insert('end',f'{a/100:.2f} → {b/100:.2f}  '+('https://csfloat.com/item/'+k if k.isdigit() else k)+'\n')
                box.configure(state='disabled')
            btn(line,'逐件明細',show)
            if r['venue']=='CSFloat':btn(line,'買入核價',lambda:(w.destroy(),buy()),True)
        more=bar(w);btn(more,'確認外站報價',lambda:(w.destroy(),comparison(n)));btn(more,'登記已買',lambda:(w.destroy(),register(n,r)))
        def follow():
            if commit({**rules,n:rules.get(n,[0,0])}):w.destroy();msg('已加入追蹤。')
        btn(line,'加入追蹤',follow,True)
    def render(*_):
        nonlocal page
        if _:page=0
        sel=tree.selection();tree.delete(*tree.get_children())
        options={'top':['品名 / 平台','件數 × 均價','Steam 求購/件','整批估收','錢包差額','現金估差','週銷 / 天數'],'market':['品名','CSFloat 含費','Market 含費','Steam 求購/日','估收/件','單件差額','狀態'],'watch':['品名','CSFloat','外站參考','買價上限','估計價差','提醒','']}
        for k,label in zip('abcdefg',options[mode]):tree.heading(k,text=label)
        def cash(p):
            if not p:return '—'
            return f'{p*fx:,.2f}' if fx else f'US${p:.2f}'
        def put(n,cells,hit=False,tone=None):
            tree.insert('','end',iid=n,values=cells,tags=(tone or ('hit' if hit else str(len(tree.get_children())%2)),))
        empty_hint.place_forget()
        if mode=='top':
            title,hint=plain(picks,issue.get(),auth['capital'])
            verdict.set(title);explain.set(hint)
            if not picks:
                inspectable=[n for n in flow if eligible(n) and n in blocked]
                if inspectable:
                    for k,label in zip('abcdefg',['本輪跳過，不建議買','週銷量','單件成本','錢包估收','單件差額','沒入選的原因','']):tree.heading(k,text=label)
                    for n in sorted(inspectable,key=lambda n:n not in live)[:8]:
                        cost=live[n][0]*fx*(1+auth['entry']/100) if n in live else None
                        net=flow[n][1][0][0] if flow[n][1] else None
                        put(n,[display(n),sum(flow[n][0]),f'${cost:.2f}' if cost else '—',f'${net:.2f}' if net else '—',f'{net-cost:+.2f}' if cost and net else '—',blocked[n]])
                else:empty_hint.place(relx=.5,rely=.53,anchor='center')
            elif picks[0]['rate']:tree.heading('f',text='估計現金差額')
            else:tree.heading('f',text='保本需換回')
            for i,r in enumerate(picks,1):
                n=r['name'];tone=r['tone']
                q=len(r['units']);bid=r['metrics'].get('bid')
                put(n,[display(n)+' · '+r['venue'],f"{q} × {r['cost']/q:.2f}",f"{bid:.2f}" if bid else '—',f"{r['net']:.2f}",f"{r['gain']:+.2f} {r['roi']:+.0%}",f"{r['profit']:+.2f}" if r['rate'] else f"{math.ceil(1000*r['cost']/r['net'])/10:.1f}%",f"{sum(r['days']):,} / {r['cycle']:g}天"],tone=tone)
            counter.set(f'{len(picks)} 款' if picks else '')
            helptext.set('雙擊看哪裡買和為什麼入選。金額都是台幣，Steam 餘額無法直接提現。' if picks else '未達標不湊數。到市場比價查看單件價格。')
        else:
            verdict.set('查商品' if mode=='market' else '我追蹤的商品')
            explain.set('這裡只列報價，不代表適合買。回到「今日建議」看通過篩選的商品。')
            query=search.get().strip()
            def kind(n):
                for prefix,label in [('Sticker','貼紙'),('Charm','吊飾'),('Patch','布章'),('Music Kit','音樂盒'),('Sealed Graffiti','塗鴉'),('Autograph Capsule','箱子膠囊')]:
                    if n.startswith(prefix+' |'):return label
                if n.endswith((' Case',' Capsule',' Package')):return '箱子膠囊'
                if n.startswith('★'):return '刀具手套'
                if n.endswith(tuple('('+w+')' for w in wear)):return '槍皮'
                return '其他'
            def val(n):return min((p for p in (live.get(n,(0,))[0]*(1+auth['entry']/100),market.get(n,0)*(1+cfg['marketfee']/100)) if p),default=0)
            try:limit=number(budget.get())
            except ValueError:limit=0
            src=rules if mode=='watch' else pool
            upper=min(auth['capital'],auth['budget'],auth['capital']*cfg['share']/100)
            if mode=='market':src=[n for n in src if eligible(n) and fx and 0<val(n)*fx<=upper]
            names=[n for n in src if (not query or match(n,query)) and (category.get()=='所有類型' or kind(n)==category.get()) and (grade.get()=='所有磨損' or n.endswith(' ('+grades[grade.get()]+')')) and (not limit or fx and 0<val(n)*fx<=limit)]
            if order.get()=='依名稱':names.sort()
            else:names.sort(key=lambda n:(not val(n),val(n)*(1 if order.get()=='價格低到高' else -1),n))
            pages=max(1,(len(names)+99)//100);page=max(0,min(page,pages-1))
            for n in names[page*100:page*100+100]:
                a=live.get(n,(0,))[0];b=market.get(n)
                if mode=='market':
                    if a*(1+auth['entry']/100)*fx>upper:a=0
                    if b and b*(1+cfg['marketfee']/100)*fx>upper:b=None
                    why=blocked.get(n,'雙擊分析')
                    costs=[v*fx for v in (a*(1+auth['entry']/100),(b or 0)*(1+cfg['marketfee']/100)) if v]
                    best=min(costs,default=0)
                    quote=flow.get(n)
                    net=quote[1][0][0] if quote and quote[1] and abs(time.time()-quote[2])<600 else 0
                    bid=session.quotes[n][1].get('bid') if net and n in session.quotes else None
                    ref=refs.get(n,0)*fx if time.time()-session.ref_time<7200 else 0
                    if not net and ref:
                        net=max(0,min(math.floor(ref*.95)-2,math.floor(ref*.95/1.15)))
                        why='日價粗估，未核價'
                    put(n,[display(n),cash(a*(1+auth['entry']/100)),cash(b*(1+cfg['marketfee']/100)) if b else '—',f'{bid:.2f}' if bid else f'日 {ref:.2f}' if ref else '—',f'{net:.2f}' if net else '—',f'{net-best:+.2f}' if net and best else '—',why])
                else:
                    buy,cost=rules[n];gain=flow[n][1][0][0]-cost if eligible(n) and cost and n in flow and flow[n][1] else None
                    note='未設定' if not (buy or cost) else '待報價' if not a or not fx else '追蹤中'
                    if n in blocked and blocked[n] in ('週成交不足','七天暴漲','波動過高','無正差額或超額') or n in flow and sum(flow[n][0])<70:note='高風險'
                    if gain!=None and gain<=0:note='高風險'
                    put(n,[display(n),cash(a),cash(b),f'{buy:g}' if buy else '—',f'{gain:+.1f}' if gain!=None else '—',note],tone=None)
            counter.set(f'{len(names):,} 項   {page+1}/{pages} 頁')
            helptext.set('NT$，差額按較低含費成本計算。「日」為近 24 小時參考，非即時買單。選取商品加入追蹤後再掃描。' if mode=='market' else '雙擊設定提醒。價差按 Steam 錢包估收減持有成本。')
        tree.selection_set([n for n in sel if tree.exists(n)])
    def switch(m):
        nonlocal mode,page
        mode=m;page=0
        for k,b in nav.items():b.configure(style='Go.TButton' if m==k else 'TButton')
        for widget in filters,prev,nxt,removebtn,addbtn:widget.pack_forget()
        if m!='top':
            filters.pack(fill='x',before=panel,pady=4)
            prev.pack(side='left');nxt.pack(side='left')
        if m=='market':addbtn.pack(side='left',padx=6)
        elif m=='watch':removebtn.pack(side='left',padx=6)
        render()
    def turn(d):
        nonlocal page
        page+=d;render()
    def stop():
        nonlocal timer,auto
        if timer:root.after_cancel(timer);timer=None
        cancel.set();auto=False;toggle.configure(text='自動掃描  ·  關')
        status.set('已停止自動查價。')
        if busy:verdict.set('已停止查價');explain.set('沒有下單。')
    def start(mode):
        nonlocal timer,auto,busy
        if mode=='next':timer=None
        if trading:
            if mode=='next':timer=root.after(15000,lambda:start('next'))
            return msg('交易核對中，稍後再查。')
        if busy:return msg('正在查詢，請稍候。')
        if mode=='test':
            if not any(auth['hooks']):return messagebox.showinfo('通知','請先儲存 Discord 網址。')
            if not messagebox.askyesno('測試','傳送測試至已儲存的頻道？'):return
        else:

            if timer:root.after_cancel(timer);timer=None
            if mode=='auto':auto=True;toggle.configure(text=f'自動掃描 · {cfg["interval"]:g} 分')
            if mode!='next':session.block=False;session.offers.clear()
            progress.set('正在連線');issue.set('')
            verdict.set('正在找好賣的商品…');explain.set('先看 Steam 成交量，再查預算內的價格。')
        cancel.clear();busy=True
        c=dict(auth,cfg=cfg.copy(),extra={n:dict(v) for n,v in extra.items()},names=list(rules),rules=list(rules.values()),cancel=cancel)
        status.set('正在連線…' if mode!='test' else '正在測試，請查看連線紀錄。')
        def work():
            try:
                if mode=='test':
                    for i,u in enumerate(c['hooks']):
                        if u:post(c,i,'【測試】'+channels[i])
                    log('測試結束，請查看連線紀錄。')
                else:session.scan(c)
            except Exception as ex:
                log('查詢失敗 '+reason(ex))
                if mode!='test':events.put(('data',({},{},0,[],0,'查詢失敗 '+reason(ex))))
                if mode!='test' and c['summary']:digest(c,'這輪沒有完成，請看雷達紀錄。'+reason(ex))
            finally:events.put(('done',None))
        threading.Thread(target=work,daemon=True).start()
    flow={};receipts={};refs={};progress=StringVar()
    def tick():
        nonlocal trading,timer,busy,bal,fx,market,live,picks,page,checking,pending
        dirty=False
        while not events.empty():
            op,x=events.get()
            if op=='confirm':confirm(x)
            if op=='tradeFail':trading=False;msg('未送出，'+x)
            if op=='submitted':
                trading=False;picks.clear();session.offers.clear();dirty=True;msg(x)
                if journal.exists():review()
            if op=='names':dirty=True
            if op=='refs':refs.clear();refs.update(x);dirty=True
            if op=='progress':
                count,size=x;progress.set(f'核價 {min(count,size)}/{size}  {min(100,round(100*count/max(1,size)))}%')
            if op=='testresult':receipt.set(f'測試結果：{x}/4 個頻道已收件。詳見紀錄。')
            if op=='blocked':blocked.clear();blocked.update(x)
            if op=='flow':flow.clear();flow.update(x)
            if op=='delivery':
                channel,line=x;history.append(line);receipts[channel]=line
                receipt.set(line)
                try:writefile(folder/'discord-status.json',dict(date=now().isoformat(),channels=receipts))
                except OSError:log('Discord 狀態寫入失敗')
            if op=='upgrade':
                checking=False
                record,result,snapshot=x
                if snapshot['repo']==prefs['repo'] and snapshot['id']==prefs['id']:
                    pending=record;updateinfo.set(result);history.append(result)
                elif prefs['repo']:changes()
            if op=='catalog':market=x;fx=fx or auth['fx'] or (session.fx[1] if session.fx else 0);pool.update(x);dirty=True
            if op=='wallet':bal=x;wallet()
            if op=='data':
                market,live,fx,picks,num,err=x
                if not market and time.time()-session.lastmarket<1800:market=session.market
                pool.update(market);pool.update(live);page=0;dirty=True;wallet()
                issue.set(err)
                if err:history.append(err)
                status.set(f'{now():%H:%M}   已查 {len(flow)} 款 Steam 行情，{num} 款有第三方報價。')
            if op=='log':
                history.append(x);del history[:-300]
                if not cancel.is_set():status.set(x[:105])
            if op=='done':
                busy=False;dirty=True
                if auto and timer is None:timer=root.after(int(cfg["interval"]*60000),lambda:start('next'))
        if dirty:render();overview()
        if busy:verdict.set('查價中，舊結果只供參考')
        root.after(150,tick)
    history=list(warnings)+['上次通知 '+str(v) for v in rt.read(folder/'discord-status.json',{}).get('channels',{}).values()]
    receipt=StringVar(value='Discord 等待回覆' if auth['hooks'][2] else '每日損益未設定，請到設定貼上網址')
    def notify_page():
        z=popup('Discord 通知狀態')
        ttk.Label(z,text='已收件表示訊息已送到頻道，手機推播另由 Discord 控制。').pack(anchor='w')
        view=StringVar()
        ttk.Label(z,textvariable=view,justify='left').pack(anchor='w',pady=10)
        def refresh():
            if not z.winfo_exists():return
            view.set('\n\n'.join(receipts.get(i,name+(' · 尚待測試' if auth['hooks'][i] else ' · 尚未設定')) for i,name in enumerate(channels)))
            z.after(700,refresh)
        refresh()
        line=bar(z);btn(line,'測試四個頻道',ping,True)
        btn(line,'修改通知設定',lambda:(z.destroy(),settings()))
    def ping():
        if not any(auth['hooks']):return messagebox.showinfo('Discord','尚未設定，請按「修改通知設定」。')
        if not messagebox.askyesno('測試 Discord','向所有已存的頻道各傳一則測試訊息？'):return
        def task():
            result=[post(auth,i,'【通知測試】'+channels[i]) for i in range(4)]
            events.put(('testresult',sum(result)))
        threading.Thread(target=task,daemon=True).start()

    stats=StringVar();search=StringVar();counter=StringVar();issue=StringVar(value='、'.join(warnings))
    status=StringVar(value='免費讀取 Steam 公開行情，不用登入 Steam。掃描不扣款，買入前會要求確認。')
    root.configure(bg=bg)
    head=tk.Frame(root,bg=layer,padx=18,pady=10);head.pack(fill='x')
    tk.Label(head,text='◈   CS2    /    雷達',font=('Microsoft JhengHei UI',16,'bold'),bg=layer,fg=green).pack(side='left')
    def more():
        z=popup('更多功能')
        for name,fn in [('平台連線',settings),('填餘額',funds),('資產總覽',home),('登記買入',register),('換回現金試算',cycle),('模擬與回測',report),('進階篩選',configure),('自動更新與開機',preferences)]:
            ttk.Button(z,text=name,command=lambda fn=fn:(z.destroy(),fn())).pack(fill='x',pady=2)
    for name,fn in [('設定',more),('紀錄',records),('資產與損益',home),('庫存與出售',inventory)]:
        ttk.Button(head,text=name,command=fn).pack(side='right',padx=3)
    mainbox=ttk.Frame(root,padding=14);mainbox.pack(fill='both',expand=True)
    labels=['CSFloat 可用','CSFloat 待結算','Steam 錢包','8591','Market.CSGO']
    money=[StringVar() for _ in labels]
    tk.Label(mainbox,textvariable=verdict,bg=bg,fg=ink,font=('Microsoft JhengHei UI',18,'bold')).pack(anchor='w')
    tk.Label(mainbox,textvariable=explain,bg=bg,fg=dim,wraplength=775,justify='left').pack(anchor='w',pady=4)
    quick=bar(mainbox)
    def quickscan(cap):
        nonlocal auth
        if busy or trading:return msg('查價中，請等本輪結束或按停止。')
        if cap!=auth['capital']:
            new=dict(auth,capital=cap)
            try:writefile(folder/'radar3.dpapi',new,True)
            except Exception:return messagebox.showerror('未修改','無法儲存設定，沒有開始掃描。',parent=root)
            auth=new
        for amount,b in budget_buttons.items():b.configure(style='Go.TButton' if amount==cap else 'TButton')
        switch('top');start('once')
    ttk.Label(quick,text='預算').pack(side='left',padx=4)
    for v in (1000,2000,3000):budget_buttons[v]=btn(quick,f'NT${v:,}',lambda v=v:quickscan(v),v==auth['capital'])
    btn(quick,'重新查價',lambda:quickscan(auth['capital']))
    btn(quick,'填餘額',funds)
    btn(quick,'換現比例',cash_settings)
    btn(quick,'小額模式',small)
    overview()
    row=bar(mainbox)
    nav={k:btn(row,name,lambda k=k:switch(k)) for k,name in [('top','今日建議'),('market','市場比價'),('watch','追蹤清單')]}
    btn(row,'確認買入',buy,True);btn(row,'訂單核對',review)
    ttk.Label(row,textvariable=progress).pack(side='left')
    toggle=ttk.Button(row,text='自動掃描  ·  關',command=lambda:stop() if auto else start('auto'));toggle.pack(side='right')
    ttk.Button(row,text='停止',command=stop).pack(side='right',padx=4)
    ttk.Label(mainbox,textvariable=status,foreground=green,wraplength=775).pack(anchor='w',padx=5)

    filters=ttk.Frame(mainbox)
    ttk.Label(filters,text='搜尋 ').pack(side='left')
    ttk.Entry(filters,textvariable=search,width=19).pack(side='left')
    def combo(vals,size):
        v=StringVar(value=vals[0]);ttk.Combobox(filters,textvariable=v,values=vals,width=size,state='readonly').pack(side='left',padx=4)
        return v
    category=combo(['所有類型','貼紙','箱子膠囊','吊飾','布章','音樂盒','塗鴉'],9)
    grades={v:k for k,v in wear.items()}
    grade=combo(['所有磨損']+list(grades),9)
    order=combo(['價格低到高','價格高到低','依名稱'],11)
    budget=StringVar()
    ttk.Label(filters,text='最高 NT$ ').pack(side='left')
    ttk.Entry(filters,textvariable=budget,width=7).pack(side='left')
    helptext=StringVar()
    footer=ttk.Frame(mainbox);footer.pack(side='bottom',fill='x',pady=6)
    prev=ttk.Button(footer,text='上一頁',command=lambda:turn(-1));nxt=ttk.Button(footer,text='下一頁',command=lambda:turn(1))
    addbtn=ttk.Button(footer,text='加入追蹤',command=add);removebtn=ttk.Button(footer,text='移除追蹤',command=remove)
    ttk.Label(footer,textvariable=counter,foreground=dim).pack(side='right')
    ttk.Label(mainbox,textvariable=helptext,foreground=dim,wraplength=790).pack(side='bottom',anchor='w',pady=5)
    panel=ttk.Frame(mainbox);panel.pack(fill='both',expand=True)
    tree=ttk.Treeview(panel,columns=list('abcdefg'),show='headings')
    for k,width in zip('abcdefg',[282,132,124,118,137,142,127]):
        tree.column(k,width=width,minwidth=int(width*.77),anchor='w' if k=='a' else 'center')
    for k,bgcolor,fgcolor in [('綠','#103931','#85f6cc'),('黃','#352e1e','#ffe095'),('紅','#41232c','#ffacb5')]:
        tree.tag_configure(k,background=bgcolor,foreground=fgcolor)
    tree.tag_configure('1',background=layer);tree.tag_configure('hit',background='#103c38',foreground=green)
    sv=ttk.Scrollbar(panel,command=tree.yview);sh=ttk.Scrollbar(panel,orient='horizontal',command=tree.xview)
    tree.configure(yscrollcommand=sv.set,xscrollcommand=sh.set)
    sh.pack(side='bottom',fill='x');sv.pack(side='right',fill='y');tree.pack(fill='both',expand=True)
    empty_hint=tk.Label(panel,text='合適的商品會列在這裡',bg=bg,fg=dim,font=('Microsoft JhengHei UI',13))
    tree.bind('<Double-1>',detail)
    for var in (search,grade,category,budget,order):var.trace_add('write',render)
    bottom=ttk.Frame(mainbox);bottom.pack(side='bottom',fill='x',before=panel,pady=3)
    ttk.Button(bottom,text='Discord 狀態與測試',command=notify_page).pack(side='left')
    ttk.Label(bottom,textvariable=receipt,foreground=dim).pack(side='left',padx=6)
    ttk.Label(bottom,textvariable=updateinfo,foreground=dim).pack(side='left')
    ttk.Button(bottom,text='縮到系統匣',command=hide).pack(side='right')
    ttk.Button(bottom,text='結束',command=close).pack(side='right',padx=4)
    header();wallet();switch('top');tick()
    if os.name=='nt':
        threading.Thread(target=metadata,daemon=True).start()
        if journal.exists():root.after(600,review)
        root.protocol('WM_DELETE_WINDOW',hide);root.bind('<Unmap>',minimize)
        rt.tray(desktop_events.put)
        def ready():
            (rt.app/'ready').touch()
            desktop_tick()
            changes()
            if auth.get('summary',True):
                threading.Thread(target=startup_notice,args=(auth,prefs['monitor']),daemon=True).start()
            else:receipt.set('例行摘要已關閉')
            def first_scan():
                if pending or busy or auto:return
                if root.grab_current() is not None:root.after(1500,first_scan)
                else:start('auto')
            if prefs['monitor']:root.after(1200,first_scan)
            def periodic_update():
                if not pending:changes()
                root.after(21600000,periodic_update)
            root.after(21600000,periodic_update)
        root.after(200,ready)
    root.mainloop()
    if exitcode:sys.exit(exitcode)
if __name__=='__main__':main()
