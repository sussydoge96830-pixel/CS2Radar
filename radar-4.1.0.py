"""CS2 radar: read-only quotes, local logs and optional Discord notices."""
import csv, datetime as dt, getpass, json, math, os, re, time
from pathlib import Path
from urllib import request, parse, error
items = [s+" (Field-Tested)" for s in ("AK-47 | Slate","AWP | Atheris","M4A1-S | Black Lotus")]
channels = ["收購通知","出售通知","每日損益","風險警告"]
folder = Path(os.getenv('LOCALAPPDATA',str(Path.home()))) / 'CS2Radar'
zone = dt.timezone(dt.timedelta(hours=8))
def now(): return dt.datetime.now(zone)
import runtime4 as rt
APP_VERSION="4.1.0"
class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self,*args): return None
import sys, ctypes, threading, queue, webbrowser
from tkinter import Tk, StringVar, Text, ttk, messagebox
from ctypes import wintypes as w
import tkinter as tk
def fetch(url,body=None,key=''):
    hdr={'User-Agent':'CS2Radar/4.1','Accept':'application/json'}
    if key:
        if not re.fullmatch(r'https://csfloat\.com/api/v1/history/[^/?#]+/graph',url) and url!='https://csfloat.com/api/v1/me' and not url.startswith('https://csfloat.com/api/v1/listings?'):raise ValueError()
        hdr['Authorization']=key
    if body is not None:hdr['Content-Type']='application/json'
    req=request.Request(url,None if body is None else json.dumps(body).encode(),hdr)
    with request.build_opener(NoRedirect).open(req,timeout=18) as r:
        return json.load(r)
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
        if isinstance(n,str) and n and len(n)<180:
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
def post(c,i,msg):
    u=c['hooks'][i]
    def report(s):
        line=now().strftime('%H:%M')+' '+channels[i]+' · '+s
        events.put(('delivery',(i,line)))
    if not u:report('尚未填網址');return False
    try:
        if not valid(u):report('網址格式錯誤');return False
        res=fetch(u+'?wait=true',dict(content=msg[:1950],allowed_mentions={'parse':[]}))
        if not res.get('id'):raise ValueError()
        report('Discord 已收件');return True
    except Exception as e:
        code=getattr(e,'code',0)
        why={401:'授權失效',403:'權限不足',404:'網址已失效，請換新',429:'發送過快，稍後重試'}.get(code,'請檢查網路或網址')
        report(reason(e)+' '+why);return False
def digest(c,text):
    if not post(c,2,text) and c['hooks'][3]:
        post(c,3,'每日損益頻道無法收件，請檢查設定。\n'+text)
def offers(rows):
    for r in rows:
        i=r.get('item') or {};n=i.get('market_hash_name');p=r.get('price')
        if not n or not isinstance(n,str) or n[:1] in '=+-@':continue
        if type(p)!=int or p<=0 or r.get('type')!='buy_now' or r.get('state','listed')!='listed':continue
        ref=r.get('reference') or {}
        if not isinstance(ref,dict):ref={}
        b=ref.get('base_price') or r.get('reference_price')
        yield n,(p/100,b/100 if type(b)==int and b>0 else 0,str(r.get('id','')))
def read_sales(rows,today):
    if isinstance(rows,dict):rows=rows.get('data')
    if not isinstance(rows,list) or not rows:return None
    daily={}
    for a in rows:
        try:
            age=(today-dt.date.fromisoformat(a['day'][:10])).days
            if not 1<=age<=30:continue
            count=int(a['count']);p=float(a.get('avg_price') or 0)/100
            if count<0 or not math.isfinite(p) or count and p<=0:return None
            daily[age]=(count,p)
        except (KeyError,ValueError,TypeError,OverflowError):return None
    if not daily:return None
    vol=sum(v for d,(v,p) in daily.items() if d<=7)
    days=sum(1 for d,(v,p) in daily.items() if d<=7 and v)
    avg=sum(v*p for d,(v,p) in daily.items() if d<=7)/vol if vol else 0
    return (vol,days,avg,sum(v for v,p in daily.values()))
def risk_label(row):
    good,_,_,_,_,gain,roi,note,_=row
    if good:return '綠','符合條件'
    if gain<=0 or note in ('一週不到 7 件','異常價差','兩站差太多'):return '紅','高風險'
    return '黃','待觀察'
def assess(n,live,market,fx,c,flow):
    p,b,ident=live[n];m=market.get(n,0)
    cost=p*fx*(1+c['entry']/100)
    if cost>c['budget'] or cost<5 or (c.get('available') is not None and p*fx>c['available']):return
    sale=flow.get(n)
    refs=[v for v in (b,m,sale[2] if sale else 0) if v]
    if not refs:return
    ref=min(refs);spread=max(refs)/ref-1
    net=ref*fx*.90*(1-c['fee']/100)
    gain=net-cost;roi=gain/cost
    cap=max(0,min(c['budget'],net/1.1,net-15))
    why=''
    if gain<=0:why='估計會虧或打平'
    elif sale and sale[0]<7:why='一週不到 7 件'
    elif ref>p*2:why='異常價差'
    elif spread>.25:why='兩站差太多'
    elif not sale:why='缺成交資料'
    elif sale[0]<35 or sale[1]<5:why='買氣不夠穩'
    elif not b or not m:why='缺比價資料'
    elif cost>cap:why='利潤不夠'
    elif c.get('available') is None:why='餘額未確認'
    else:why='成交活躍且達標'
    good=why=='成交活躍且達標'
    liquidity=0 if not sale else 24*min(1,math.log1p(sale[0])/math.log(141))+16*sale[1]/7
    score=liquidity+min(.4,roi)*90+min(45,gain)*.4-15*min(spread,1)
    return (good,score,n,cost,cap,gain,roi,why,ident)
def rank(live,market,fx,c,flow=None,short=False):
    if not fx:return []
    flow=flow or {}
    pool=[r for n in live if (r:=assess(n,live,market,fx,c,flow))]
    priority={'綠':2,'黃':1,'紅':0}
    if short:return sorted(pool,key=lambda r:r[1],reverse=True)[:40]
    return sorted(pool,key=lambda r:(priority[risk_label(r)[0]],r[1]),reverse=True)[:20]
def history_for(session,c,pre):
    today=dt.datetime.now(dt.timezone.utc).date()
    if getattr(session,'date',None)!=today:session.date=today;session.sales={}
    results={};bad=0
    for j,(_,_,n,*_) in enumerate(pre):
        if c['cancel'].is_set():break
        if n not in session.sales:
            if session.block or session.until>time.time() or bad>=3:continue
            log(f'查最近成交   {j+1} / {len(pre)}    {n}')
            url='https://csfloat.com/api/v1/history/'+parse.quote(n,safe='')+'/graph'
            try:
                deal=read_sales(fetch(url,key=c['key']),today)
                if deal:session.sales[n]=deal
                bad=0
            except Exception as e:
                code=getattr(e,'code',0);bad+=1
                if code in (401,403,429):
                    if code==429:
                        try:wait=int(e.headers.get('Retry-After',3600))
                        except Exception:wait=3600
                        session.until=time.time()+max(3600,wait)
                    log('成交資料暫停 '+reason(e));bad=3
            if c['cancel'].wait(1.5):break
        if n in session.sales:results[n]=session.sales[n]
    return results
class Session:
    def __init__(self):
        self.last={};self.old={};self.day='';self.fx=None;self.until=0;self.block=False
    def scan(self,c):
        def alert(i,label,msg):
            if time.time()-self.last.get(label,0)>21600:
                self.last[label]=time.time();post(c,i,msg)
            else:log(msg)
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
        market={};live={};count=0;problem=''
        try:market=backup()
        except Exception as e:log('Market.CSGO '+reason(e))
        stop=c['cancel']
        if stop.is_set():return
        events.put(('data',(market,{},fx,[],0,'查詢 CSFloat…')))
        if self.block:problem='CSFloat 拒絕存取，請檢查金鑰。'
        elif time.time()<self.until:problem='CSFloat 暫停，等待重試。'
        else:
            def page(**params):
                res=fetch('https://csfloat.com/api/v1/listings?'+parse.urlencode(dict(type='buy_now',**params)),key=c['key'])
                for n,val in offers(res['data'] if isinstance(res,dict) else res):
                    if n not in live or val[0]<live[n][0]:live[n]=val
                return res.get('cursor') if isinstance(res,dict) else None
            try:
                for order in ['best_deal','most_recent']:
                    cursor=None
                    for j in range(3):
                        if stop.is_set():return
                        params=dict(sort_by=order,limit=50)
                        if fx:params.update(min_price=max(1,int(500/fx)),max_price=int(100*c['budget']/fx)+1)
                        if cursor:params['cursor']=cursor
                        cursor=page(**params)
                        log(f'跨類別掃描 • {len(live)} 種 CSFloat 品項')
                        if stop.wait(2):return
                        if not cursor:break
                for j,n in enumerate(c['names']):
                    if stop.is_set():return
                    page(market_hash_name=n,sort_by='lowest_price',limit=5)
                    log(f'追蹤品項 {j+1}/{len(c["names"])}   ·   {n}')
                    if stop.wait(2):return
            except Exception as e:
                code=getattr(e,'code',None)
                problem='CSFloat '+reason(e)
                if code in (401,403):
                    self.block=True;problem+='，已暫停。'+('請檢查授權。' if c['key'] else '設定中未填金鑰。')
                elif code==429:
                    try:wait=int(e.headers.get('Retry-After',3600))
                    except Exception:wait=3600
                    self.until=time.time()+max(3600,wait);problem+='，至少一小時後再試。'
                alert(3,'error',problem)
        if stop.is_set():return
        c['available']=bal[0]*fx if bal and fx else (float(c['money'][0]) if c['money'][0] else None)
        pre=rank(live,market,fx,c,short=True)
        flow=history_for(self,c,pre)
        if stop.is_set():return
        events.put(('flow',flow))
        picks=rank({r[2]:live[r[2]] for r in pre},market,fx,c,flow)
        if pre and len(flow)<len(pre):problem+=f' 成交紀錄僅取得 {len(flow)}/{len(pre)}，缺資料不標綠。'
        if not picks and c['available'] is not None and fx:problem+=' 可用額度內無可評估品項。'
        if c['available'] is None:problem+=' 未核對可用餘額，僅按單件上限篩選。'
        if not fx:problem+=' 缺匯率，請至設定輸入。'
        if not market:problem+=' 外站無資料。'
        if not live and not problem:problem='未取得 CSFloat 掛價'
        events.put(('data',(market,live,fx,picks,len(live),problem)))
        counts=[sum(risk_label(r)[0]==k for r in picks) for k in '綠黃紅']
        lines=[f'【{stamp:%H:%M} 掃描結果】查到 {len(live)} 種 CSFloat 商品，列出 {len(picks)} 項',f'🟢 符合條件 {counts[0]}　🟡 待觀察 {counts[1]}　🔴 高風險 {counts[2]}']
        if not counts[0]:lines.append('這輪沒有符合條件的商品。')
        if problem:lines.append(problem[:180])
        for i,r in enumerate(picks,1):
            name=r[2];sold=str(flow[name][0])+' 件' if name in flow else '未知'
            lines.append(f'{i}. '+dict(綠='🟢',黃='🟡',紅='🔴')[risk_label(r)[0]]+f' {name[:39]} {r[6]:+.1%}｜近7天 {sold}')
        lines.append('百分比是估計報酬，未計提款費，非勝率。')
        if c.get('summary',True):digest(c,'\n'.join(lines))
        for good,score,n,cost,cap,gain,roi,note,ident in [r for r in picks if r[0]][:3]:
            if stop.is_set():return
            if good and ident.isascii() and ident.isdigit():
                ask=math.ceil(max(cost*1.1,cost+15)/(1-c['fee']/100)/fx*100)/100
                alert(0,'top:'+n,f'🟢【符合條件】{n} 估計 {roi:+.1%}，7 天賣出 {flow[n][0]} 件。  含費 NT${cost:.1f} / 上限 NT${math.floor(cap)} / 目標售價 US${ask:.2f}。未下單，非保證收益。 <https://csfloat.com/item/{ident}>')
        signals=[]
        for i,n in enumerate(c['names']):
            if stop.is_set():return
            for src,p in [('CSFloat',live.get(n,(0,))[0]),('Market.CSGO',market.get(n))]:
                if p:
                    try:
                        with (folder/'quotes-v2.csv').open('a',encoding='utf-8-sig',newline='') as f:
                            csv.writer(f).writerow([now().isoformat(),src,("'"+n if n[:1] in "=+-@" else n),p,fx or ''])
                    except OSError:log('報價紀錄寫入失敗')
            if n not in live:continue
            usd=live[n][0]
            if n in self.old and abs(usd/self.old[n]-1)>=.05:alert(3,n+'r',n+' 掛價變動超過 5%')
            self.old[n]=usd
            if not fx:continue
            buy,cost=c['rules'][i];price=usd*fx
            if buy and price<=buy:alert(0,n+'b',n+' 掛價達標 NT$%.2f，未計入金費。'%price)
            if cost:
                gain=price*(1-c['fee']/100)-cost
                line=n+' 單件估算 NT$%+.2f，未扣提款費'%gain
                signals.append(line)
                if gain>=max(15,cost*.1):
                    target=math.ceil(max(cost*1.1,cost+15)/(1-c['fee']/100)/fx*100)/100
                    alert(1,n+'s',line+f'，目標上架價至少 US${target:.2f}。請到 CSFloat 核對後自行上架及交付。')
        if signals and stamp.hour>=21 and self.day!=day:
            self.day=day;post(c,2,('晚間估值 • 僅列有報價的持有品項，非已實現損益\n'+'\n'.join(signals))[:1900])
wear={'Field-Tested':'久經 FT','Minimal Wear':'略磨 MW','Factory New':'嶄新 FN','Well-Worn':'破損 WW','Battle-Scarred':'戰痕 BS'}
base=[n.split(' (')[0] for n in items]+['AK-47 | Ice Coaled','AK-47 | The Empress','AK-47 | Legion of Anubis','AWP | Fever Dream','AWP | Neo-Noir','AWP | Mortis','M4A1-S | Decimator','M4A1-S | Nightmare','M4A4 | The Emperor','USP-S | Cortex','USP-S | Cyrex','Desert Eagle | Mecha Industries','Glock-18 | Water Elemental']
catalog0=[f'{b} ({w})' for w in wear for b in base]+['AK-47 | Redline (Field-Tested)','Revolution Case','Recoil Case','Kilowatt Case','Fracture Case','Dreams & Nightmares Case']
defaults=catalog0[:16]
def display(n):
    for w,k in wear.items():
        if n.endswith(' ('+w+')'):return n[:-(len(w)+3)]+'   ·   '+k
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
    auth.setdefault('summary',True)
    auth.setdefault('entry',4.5);auth.setdefault('budget',350);auth.setdefault('sync',True);auth.setdefault('money',['']*5)
    rules={n:[0,0] for n in defaults}
    for i,n in enumerate(items):rules[n]=[number(old.get(str(i)+str(j))) for j in range(2)]
    try:
        data=json.loads((folder/'watch3.json').read_text(encoding='utf-8'))
        rules={n:[number(a),number(b)] for n,(a,b) in data.items()}
    except FileNotFoundError:pass
    except Exception:warnings.append('清單讀取失敗，暫用預設')
    return auth,rules,warnings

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
        exitcode=code;cancel.set();root.destroy()
    def hide():
        if tray_ready:root.withdraw()
        else:root.iconify()
    def minimize(e):
        if e.widget==root and tray_ready and root.state()=='iconic':root.after_idle(root.withdraw)
    def changes():
        nonlocal checking
        if checking or not prefs['repo']:return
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
        ttk.Checkbutton(w,text='啟動後自動掃描，完成後每 30 分鐘再掃描',variable=monitor).pack(anchor='w')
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
        if pending and not busy and root.grab_current() is None and len([w for w in root.winfo_children() if isinstance(w,tk.Toplevel)])==0:
            try:
                rt.save(rt.app/'pending.json',pending)
            except OSError:
                pending=None;updateinfo.set('寫入更新失敗，保留原版。')
            else:close(42);return
        root.after(700,desktop_tick)
    desktop_events=queue.Queue()
    def settings():
        if busy:return msg("請先按停止並等待本輪結束。")
        w=popup('設定  /  只需儲存一次')
        ttk.Label(w,text='只保存在這個 Windows 帳戶。空白欄位保持原設定。').pack(anchor='w')
        fields=[]
        for i,(label,initial) in enumerate(zip(['CSFloat 金鑰']+channels+['美元換台幣','賣方費率 %','入金預留 %','單件上限 NT$'],[auth['key']]+auth['hooks']+[auth['fx'],auth['fee'],auth['entry'],auth['budget']])):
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
        sync=tk.BooleanVar(value=auth['sync'])
        ttk.Checkbutton(w,text='更新時嘗試讀取 CSFloat 餘額',variable=sync).pack(anchor='w')
        summary=tk.BooleanVar(value=auth['summary'])
        ttk.Checkbutton(w,text='啟動時及每輪掃完，傳訊息到「每日損益」',variable=summary).pack(anchor='w')
        def save():
            if busy:return msg('本輪結束後再儲存。')
            nonlocal auth,bal
            vals=[e.get().strip() for e in fields]
            x=['' if a=='-' else a or b for a,b in zip(vals,[auth['key']]+auth['hooks'])]
            if x[0] and not re.fullmatch('[A-Za-z0-9_-]{20,128}',x[0]):return messagebox.showerror('未儲存','請檢查 CSFloat 金鑰格式。',parent=w)
            if any(u and not valid(u) for u in x[1:]):return messagebox.showerror('未儲存','請檢查 Discord Webhook 網址。',parent=w)
            try:
                new=dict(auth,summary=summary.get(),key=x[0],hooks=x[1:],fx=number(vals[5]),fee=number(vals[6]),entry=number(vals[7]),budget=number(vals[8]),sync=sync.get())
                if new['fee']>=100 or new['budget']<5:raise ValueError()
                writefile(folder/'radar3.dpapi',new,True)
            except Exception as ex:return messagebox.showerror('未儲存','請檢查數值與 Windows 加密。 '+reason(ex),parent=w)
            auth=new;bal=None;picks.clear();session.block=False;w.destroy();header();wallet();render();msg('已儲存，下次查詢套用。')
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
        if rules.get(n,[0,0])[1] and fx:
            cost=rules[n][1]
            ask=math.ceil(max(cost*1.1,cost+15)/(1-auth['fee']/100)/fx*100)/100
            ttk.Label(w,text=f'依已存成本，目標上架價至少 US${ask:.2f}，未計提款費。').pack()
            btn(bar(w),'前往 CSFloat 自行上架',lambda:webbrowser.open('https://csfloat.com/'))
        ttk.Label(w,text='留空即關閉。出售提醒需估計增幅達 10% 且至少 NT$15。').pack()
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
        stats.set('CSFloat 金鑰 '+('已載入' if auth['key'] else '未設定')+'     •     Discord %d/4'%sum(map(bool,auth['hooks'])))
    def wallet():
        for i,v in enumerate(money):
            if i<2 and bal and bal[i]!=None:
                v.set('US$%.2f'%bal[i]+(' ≈ NT$%.0f'%(fx*bal[i]) if fx else ''))
            else:
                amount=auth['money'][i]
                v.set('NT$%s · 手填'%amount if amount else '未取得')
    def funds():
        if busy:return msg("請先按停止並等待本輪結束。")
        w=popup('平台餘額  /  手動紀錄')
        ttk.Label(w,text='填入各平台可用台幣，空白表示未知。CSFloat 查詢成功時優先顯示線上數字。',wraplength=440).pack()
        fields=[]
        for label,value in zip(labels,auth['money']):
            line=bar(w);ttk.Label(line,text=label,width=22).pack(side='left')
            e=ttk.Entry(line);e.insert(0,value);e.pack();fields.append(e)
        def save():
            if busy:return msg('本輪結束後再儲存。')
            try:
                data=[str(round(number(e.get()),2)) if e.get().strip() else '' for e in fields]
                writefile(folder/'radar3.dpapi',dict(auth,money=data),True)
            except Exception:return messagebox.showerror('未儲存','請檢查金額與 Windows 加密。',parent=w)
            auth['money']=data;wallet();picks.clear();render();w.destroy();msg('餘額已儲存，請重新掃描。')
        btn(bar(w),'儲存餘額',save,True)
    def detail(*_):
        if not tree.selection():return
        n=tree.selection()[0]
        if mode=='watch':return edit()
        w=popup('價格分析')
        price,baseprice,ident=live.get(n,(0,0,''))
        text=display(n)+'\n\n'
        for title,val in [('CSFloat 本輪掛價',price),('平台基準價',baseprice),('Market.CSGO 外站掛價',market.get(n))]:
            text+=title+'    '+(f'US${val:.2f}' if val else '未取得')+'\n'
        row=next((r for r in picks if r[2]==n),None)
        if row and fx:
            good,score,_,cost,cap,gain,roi,note,_=row
            tone,decision=risk_label(row)
            text=f'{display(n)}\n{decision}  ·  估計 {roi:+.1%}  ·  {note}\n\n'
            text+=f'買這件約花 NT${cost:.2f}，含 {auth["entry"]:g}% 費用預留。\n估計拿回 NT${cost+gain:.2f}，差額 NT${gain:+.2f}。\n'
            if n in flow:
                volume,days,avg,v30=flow[n]
                text+=f'近 7 天賣出 {volume} 件，平均每天 {volume/7:.1f} 件，{days} 天有成交。近 30 天共 {v30} 件。\n'
                if avg:text+=f'近一週實際成交均價約 NT${avg*fx:.2f}。\n'
            else:text+='查不到這件的成交紀錄，無法判斷好不好賣。\n'
            if cap>0:text+=f'含費最多花 NT${math.floor(cap)}，才有機會達到預設目標。\n'
            else:text+='目前算不出能達標的買價。\n'
            ask=math.ceil(max(cost*1.1,cost+15)/(1-auth['fee']/100)/fx*100)/100
            text+=f'想賺至少 10% 且不少於 NT$15，至少要賣 US${ask:.2f}。\n'
            text+=f'\n怎麼算？取可用的成交均價、平台參考價、外站掛價中最低的價格，打九折後扣 {auth["fee"]:g}% 賣方費。\n'
            avail=bal[0]*fx if bal and fx else (float(auth['money'][0]) if auth['money'][0] else None)
            if avail is not None:text+=f'用平台餘額買一件，約剩 NT${avail-price*fx:.1f}。\n'
        text+='實際賣價會變動，未計固定入金費或提款費。'
        ttk.Label(w,text=text,wraplength=520,justify='left').pack(anchor='w')
        line=bar(w)
        if ident.isascii() and ident.isdigit():
            def review():
                if messagebox.askokcancel('前往商品頁',f'{n}\n本輪掛價 US${price:.2f}。請核對最新價格、磨損與收件人。\n按確定只會開啟 CSFloat，購買與交易確認由你操作。',parent=w):
                    webbrowser.open('https://csfloat.com/item/'+ident)
            btn(line,'前往核對商品',review,True)
        def follow():
            if commit({**rules,n:rules.get(n,[0,0])}):w.destroy();msg('已加入追蹤。')
        btn(line,'加入追蹤',follow,True)
    def render(*_):
        nonlocal page
        if _:page=0
        sel=tree.selection();tree.delete(*tree.get_children())
        options={'top':['品名  /  雙擊看原因','買入約花','估計賺賠','7 天賣出','為什麼','估計報酬'],'market':['品名與磨損','CSFloat','外站參考','類型','追蹤','操作'],'watch':['品名與磨損','CSFloat','外站參考','買價上限','估計價差','提醒']}
        for k,label in zip('abcdef',options[mode]):tree.heading(k,text=label)
        def cash(p):
            if not p:return '—'
            return f'NT${p*fx:,.1f}' if fx else f'US${p:.2f}'
        def put(n,cells,hit=False,tone=None):
            tree.insert('','end',iid=n,values=cells,tags=(tone or ('hit' if hit else str(len(tree.get_children())%2)),))
        if mode=='top':
            for i,(good,score,n,cost,cap,gain,roi,note,ident) in enumerate(picks,1):
                tone,desc=risk_label(picks[i-1])
                sold=f'{flow[n][0]:,} 件' if n in flow else '未知'
                put(n,[f'{i:02}   '+display(n),f'NT${cost:.1f}',f'{gain:+.1f} 元',sold,note,f'{desc} {roi:+.1%}'],tone=tone)
            counter.set(f'{len(picks)} / 20 項')
            helptext.set('綠＝符合條件　黃＝待觀察　紅＝高風險　｜　百分比為估計報酬，並非勝率。雙擊看買價上限。' if picks else '按「開始找商品」。若沒有符合預算的報價，清單會留空。')
        else:
            query=search.get().strip()
            def kind(n):
                if n.startswith('Sticker |'):return '貼紙'
                if n.endswith((' Case',' Capsule',' Package')):return '箱子膠囊'
                if n.startswith('★'):return '刀具手套'
                if n.endswith(tuple('('+w+')' for w in wear)):return '槍皮'
                return '其他'
            def val(n):return live.get(n,(0,))[0] or market.get(n,0)
            try:limit=number(budget.get())
            except ValueError:limit=0
            src=rules if mode=='watch' else pool
            names=[n for n in src if (not query or match(n,query)) and (category.get()=='所有類型' or kind(n)==category.get()) and (grade.get()=='所有磨損' or n.endswith(' ('+grades[grade.get()]+')')) and (not limit or fx and 0<val(n)*fx<=limit)]
            if order.get()=='依名稱':names.sort()
            else:names.sort(key=lambda n:(not val(n),val(n)*(1 if order.get()=='價格低到高' else -1),n))
            pages=max(1,(len(names)+99)//100);page=max(0,min(page,pages-1))
            for n in names[page*100:page*100+100]:
                a=live.get(n,(0,))[0];b=market.get(n)
                if mode=='market':put(n,[display(n),cash(a),cash(b),kind(n),'已追蹤' if n in rules else '—','雙擊分析'])
                else:
                    buy,cost=rules[n];gain=a*fx*(1-auth['fee']/100)-cost if cost and a and fx else None
                    note='未設定' if not (buy or cost) else '待報價' if not a or not fx else '追蹤中'
                    if buy and a and fx and a*fx<=buy:note='到達買價'
                    if gain!=None and gain>=max(15,cost*.1):note='可查賣價'
                    put(n,[display(n),cash(a),cash(b),f'{buy:g}' if buy else '—',f'{gain:+.1f}' if gain!=None else '—',note],note in ['到達買價','可查賣價'])
            counter.set(f'{len(names):,} 項   {page+1}/{pages} 頁')
            helptext.set('預算採 CSFloat 掛價，缺價用外站。可按 Ctrl 多選，加入追蹤後再掃描會逐項查價。' if mode=='market' else '雙擊設定提醒。只有 CSFloat 掛價觸發通知，估計價差未扣提款費。')
        tree.selection_set([n for n in sel if tree.exists(n)])
    def switch(m):
        nonlocal mode,page
        mode=m;page=0
        for k,b in nav.items():b.configure(style='Go.TButton' if m==k else 'TButton')
        for widget in filters,prev,nxt,removebtn,addbtn:widget.pack_forget()
        if m!='top':
            filters.pack(fill='x',before=panel,pady=4)
            prev.pack(side='left');nxt.pack(side='left')
        if m!='watch':addbtn.pack(side='left',padx=6)
        else:removebtn.pack(side='left',padx=6)
        render()
    def turn(d):
        nonlocal page
        page+=d;render()
    def stop():
        nonlocal timer,auto
        if timer:root.after_cancel(timer);timer=None
        cancel.set();auto=False;toggle.configure(text='自動掃描  ·  關')
        status.set('已停止排程。進行中的網路請求可能稍後結束。')
    def start(mode):
        nonlocal timer,auto,busy
        if mode=='next':timer=None
        if busy:return msg('正在查詢，請稍候。')
        if mode=='test':
            if not any(auth['hooks']):return messagebox.showinfo('通知','請先儲存 Discord 網址。')
            if not messagebox.askyesno('測試','傳送測試至已儲存的頻道？'):return
        else:

            if timer:root.after_cancel(timer);timer=None
            if mode=='auto':auto=True;toggle.configure(text='自動掃描  ·  30 分')
            if mode!='next':session.block=False
            live.clear();market.clear();picks.clear();issue.set('');render()
        cancel.clear();busy=True
        c=dict(auth,names=list(rules),rules=list(rules.values()),cancel=cancel)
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
                if mode!='test' and c['summary']:digest(c,'這輪沒有完成，請看雷達紀錄。'+reason(ex))
            finally:events.put(('done',None))
        threading.Thread(target=work,daemon=True).start()
    flow={};receipts={}
    def tick():
        nonlocal timer,busy,bal,fx,market,live,picks,page,checking,pending
        dirty=False
        while not events.empty():
            op,x=events.get()
            if op=='testresult':receipt.set(f'測試結果：{x}/4 個頻道已收件。詳見紀錄。')
            if op=='flow':flow.clear();flow.update(x)
            if op=='delivery':
                channel,line=x;history.append(line);receipts[channel]=line
                receipt.set(receipts.get(2,line) if '已收件' in line else line)
            if op=='upgrade':
                checking=False
                record,result,snapshot=x
                if snapshot['repo']==prefs['repo'] and snapshot['id']==prefs['id']:
                    pending=record;updateinfo.set(result);history.append(result)
                elif prefs['repo']:changes()
            if op=='wallet':bal=x;wallet()
            if op=='data':
                market,live,fx,picks,num,err=x
                pool.update(market);pool.update(live);page=0;dirty=True;wallet()
                issue.set(err)
                status.set(f'{now():%H:%M}   •   CSFloat {num:,} 項    /    Market.CSGO {len(market):,} 項    /    追蹤 {len(rules)} 項')
            if op=='log':
                history.append(x);del history[:-300]
                if not cancel.is_set():status.set(x[:105])
            if op=='done':
                busy=False
                if auto and timer is None:timer=root.after(1800000,lambda:start('next'))
        if dirty:render()
        root.after(150,tick)
    history=list(warnings)
    receipt=StringVar(value='Discord 等待回覆' if auth['hooks'][2] else '每日損益未設定，請到設定貼上網址')
    def ping():
        if not any(auth['hooks']):return settings()
        if not messagebox.askyesno('測試 Discord','向所有已存的頻道各傳一則測試訊息？'):return
        def task():
            result=[post(auth,i,'【通知測試】'+channels[i]) for i in range(4)]
            events.put(('testresult',sum(result)))
        threading.Thread(target=task,daemon=True).start()

    stats=StringVar();search=StringVar();counter=StringVar();issue=StringVar(value='、'.join(warnings))
    status=StringVar(value='按「開始找商品」開始。只讀行情，不會下單。')
    root.configure(bg=bg)
    head=tk.Frame(root,bg=layer,padx=18,pady=10);head.pack(fill='x')
    tk.Label(head,text='◈   CS2    /    雷達',font=('Microsoft JhengHei UI',16,'bold'),bg=layer,fg=green).pack(side='left')
    for l,fn in [('偏好設定',preferences),('設定',settings),('紀錄',records),('填餘額',funds)]:ttk.Button(head,text=l,command=fn).pack(side='right',padx=3)
    tk.Label(head,textvariable=stats,bg=layer,fg=dim).pack(side='right',padx=10)
    mainbox=ttk.Frame(root,padding=14);mainbox.pack(fill='both',expand=True)
    cards=bar(mainbox);labels=['CSFloat 可用','CSFloat 待結算','Steam 錢包','8591','Market.CSGO']
    money=[StringVar() for _ in labels]
    for j,name in enumerate(labels):
        cards.columnconfigure(j,weight=1,uniform='card')
        card=tk.Frame(cards,bg=layer,padx=9,pady=8);card.grid(row=0,column=j,sticky='ew',padx=3)
        tk.Label(card,text=name,bg=layer,fg=dim).pack(anchor='w')
        tk.Label(card,textvariable=money[j],font=('Microsoft JhengHei UI',10,'bold'),bg=layer,fg=green if j==0 else ink,wraplength=150).pack(anchor='w')
    row=bar(mainbox)
    nav={k:btn(row,name,lambda k=k:switch(k)) for k,name in [('top','前 20 名'),('market','市場搜尋'),('watch','我的追蹤')]}
    ttk.Button(row,text='開始找商品',style='Go.TButton',command=lambda:start('once')).pack(side='right',padx=4)
    toggle=ttk.Button(row,text='自動掃描  ·  關',command=lambda:stop() if auto else start('auto'));toggle.pack(side='right')
    ttk.Button(row,text='停止',command=stop).pack(side='right',padx=4)
    ttk.Label(mainbox,textvariable=status,foreground=green,wraplength=775).pack(anchor='w',padx=5)
    ttk.Label(mainbox,textvariable=issue,foreground='#ffc872',wraplength=775).pack(anchor='w',padx=5)
    filters=ttk.Frame(mainbox)
    ttk.Label(filters,text='搜尋 ').pack(side='left')
    ttk.Entry(filters,textvariable=search,width=19).pack(side='left')
    def combo(vals,size):
        v=StringVar(value=vals[0]);ttk.Combobox(filters,textvariable=v,values=vals,width=size,state='readonly').pack(side='left',padx=4)
        return v
    category=combo(['所有類型','貼紙','箱子膠囊','槍皮','刀具手套','其他'],9)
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
    tree=ttk.Treeview(panel,columns=list('abcdef'),show='headings')
    for k,width in zip('abcdef',[307,110,108,100,142,161]):
        tree.column(k,width=width,minwidth=int(width*.77),anchor='w' if k=='a' else 'center')
    for k,bgcolor,fgcolor in [('綠','#103931','#85f6cc'),('黃','#352e1e','#ffe095'),('紅','#41232c','#ffacb5')]:
        tree.tag_configure(k,background=bgcolor,foreground=fgcolor)
    tree.tag_configure('1',background=layer);tree.tag_configure('hit',background='#103c38',foreground=green)
    sv=ttk.Scrollbar(panel,command=tree.yview);sh=ttk.Scrollbar(panel,orient='horizontal',command=tree.xview)
    tree.configure(yscrollcommand=sv.set,xscrollcommand=sh.set)
    sh.pack(side='bottom',fill='x');sv.pack(side='right',fill='y');tree.pack(fill='both',expand=True)
    tree.bind('<Double-1>',detail)
    for var in (search,grade,category,budget,order):var.trace_add('write',render)
    bottom=ttk.Frame(mainbox);bottom.pack(side='bottom',fill='x',before=panel,pady=3)
    ttk.Button(bottom,text='測試 Discord',command=ping).pack(side='left')
    ttk.Label(bottom,textvariable=receipt,foreground=dim).pack(side='left',padx=6)
    ttk.Label(bottom,textvariable=updateinfo,foreground=dim).pack(side='left')
    ttk.Button(bottom,text='縮到系統匣',command=hide).pack(side='right')
    ttk.Button(bottom,text='結束',command=close).pack(side='right',padx=4)
    header();wallet();switch('top');tick()
    if os.name=='nt':
        root.protocol('WM_DELETE_WINDOW',hide);root.bind('<Unmap>',minimize)
        rt.tray(desktop_events.put)
        def ready():
            (rt.app/'ready').touch()
            desktop_tick()
            changes()
            if auth.get('summary',True):
                threading.Thread(target=digest,args=(auth,'慧嫝交易雷達 4.1 已啟動。'+('即將掃描，每輪完成後約 30 分鐘再查。' if prefs['monitor'] else '自動掃描已關閉。')),daemon=True).start()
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
