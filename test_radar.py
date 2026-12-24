import time,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock,patch
from urllib.parse import urlparse,parse_qs
import radar as r
N='Sticker | Demo'
BAD='Souvenir P250 | Black & Tan (Well-Worn)'
def cfg(capital=3000):
 return dict(fx=1,available=capital,capital=capital,budget=5000,entry=0,money=[str(capital)]+['']*4,names=[BAD],rules=[[6000,0]],metrics={},cfg=r.policy(),hooks=['']*4,key='',sync=False,cancel=Mock(is_set=lambda:False,wait=lambda s:False))
def score(capital=3000,cost=20,net=40,qty=20,n=N,monthly=6000,days=None):
 c=cfg(capital)
 c['metrics'][n]=dict(volume=monthly,active=28,cv=.1,jump=.01)
 return r.rank({n:{str(i):cost for i in range(qty)}},{n:(days or [400]*7,[(net,qty)],time.time(),r.PUBLIC)},1,c)
class Test(unittest.TestCase):
 def test_limits(self):
    for cap in (1000,2000,3000):
        for price in (3500,cap+1):
            self.assertFalse(score(cap,price,price+999))
        a=score(cap)
        self.assertTrue(a)
        self.assertLessEqual(a[0]['cost'],cap*.25)
    self.assertEqual(score(3000,10,15,20)[0]['gain'],100)
    self.assertFalse(score(3000,3500,3600,1))
    self.assertFalse(score(3000,20,40,20,BAD))
    self.assertFalse(score(monthly=3))
    self.assertFalse(score(days=[0,0,0,0,0,0,900]))
    self.assertFalse(score(monthly=2999))
    self.assertTrue(score(n='Revolution Case'))
    self.assertTrue(score(n='Example Capsule'))
 def test_bulk(self):
    for cap in (1000,2000,3000):
        c=cfg(cap);c['entry']=5
        names=['Sticker | Demo'+str(i) for i in range(40)]
        c['metrics']={n:dict(volume=9000,active=30,cv=.1,jump=.05) for n in names}
        flow={n:([1000]*7,[(60,3),(50,35),(1,12)],time.time(),r.PUBLIC) for n in names}
        lots={n:{str(i):20 for i in range(50)} for n in names}
        z=r.rank(lots,flow,1,c)
        assert z and sum(row['cost'] for row in z)<=.8*cap and max(row['cost'] for row in z)<=.25*cap
        assert all(len(row['units'])<=38 and row['cost']==len(row['units'])*21 for row in z)
        c['available']=0;assert not r.rank(lots,flow,1,c)
        c['available']=cap;c['metrics']={};assert not r.rank(lots,flow,1,c)
 def test_scan(self):
    now=time.time()
    queries=[]
    def page(n,currency=30,age=0):
        import json
        def state(key,data):
            return dict(state=dict(data=data,status="success",dataUpdatedAt=(now-age)*1000),queryKey=["market",key,730,n])
        chart=dict(ecurrency=currency,prices=[dict(time=int(now//3600)*3600-3600-i*86400,purchases=500,price_median=55) for i in range(30)])
        bids=dict(eCurrency=currency,amtMaxBuyOrder=5500,rgCompactBuyOrders=[5500,40,5200,30])
        return json.dumps(json.dumps([state("pricehistory",chart),state("orderbook",bids)],separators=(',',':')))
    self.assertRaises(ValueError,r.public_quote,N,page(N,age=1801),32,now)
    self.assertRaises(ValueError,r.public_quote,N,page(N,3),32,now)
    self.assertRaises(ValueError,r.public_quote,N,page(BAD),32,now)
    self.assertEqual(r.public_quote(N,page(N,1),32,now)[1]['volume'],15000)
    self.assertEqual(r.public_quote(N,page(N),32,now)[0][1][0],(45,40))
    def mock_fetch(url,body=None,key=''):
        q=parse_qs(urlparse(url).query);n=q['market_hash_name'][0]
        assert n!=BAD and n!='Sticker | Thin'
        queries.append(n)
        return {'data':[dict(item=dict(market_hash_name=n),price=p,type='buy_now',id=str(len(queries)*100+i)) for i,p in enumerate([350000]+[2000]*30)]}
    with tempfile.TemporaryDirectory() as d,patch.object(r,'folder',Path(d)),patch.object(r,'readpage',page),patch.object(r,'fetch',mock_fetch),patch.object(r,'post',return_value=True) as send:
        sess=r.Session();sess.lastmarket=now
        sess.scan(cfg(1000))
        assert len(queries)>8 and all(BAD not in call.args[2] for call in send.call_args_list)
        rows=[]
        while not r.events.empty():
            op,x=r.events.get()
            if op=='data':rows=x[3]
        assert rows and sum(y['cost'] for y in rows)<=800
        assert all(y['metrics']['active']>=25 and y['cycle']>=9 for y in rows)
        queries.clear();sess.steam_until=now+1800;sess.scan(cfg());assert not queries

class DiscordTest(unittest.TestCase):
 def test_hooks(self):
    c=cfg();c['hooks']=['https://discord.com/api/webhooks/'+'0'*18+'/'+str(i)*50 for i in range(4)]
    with tempfile.TemporaryDirectory() as d,patch.object(r,'folder',Path(d)),patch.object(r,'fetch',return_value={'id':'123456'}) as send:
        r.startup_notice(c,True)
        assert send.call_count==4
        assert all(m.args[0].endswith('?wait=true') and m.args[1]['allowed_mentions']=={'parse':[]} for m in send.call_args_list)
        r.startup_notice(c,True);assert send.call_count==5
        send.side_effect=[r.error.HTTPError('',404,'',{},None),{'id':'1'}]
        assert r.digest(c,'empty') and send.call_args.args[0].startswith(c['hooks'][3])
        send.side_effect=[r.error.HTTPError('',429,'',{'Retry-After':'0.1'},None),{'id':'2'}]
        with patch.object(r.time,'sleep') as pause:
            assert r.post(c,1,'test') and pause.call_count==1
        send.side_effect=None;send.reset_mock()
        c['hooks'][3]='';c['money'][0]='0'
        r.Session().scan(c)
        assert send.call_count==1 and send.call_args.args[0].startswith(c['hooks'][2])
class Simple(unittest.TestCase):
 def test_empty(self):
    self.assertEqual(r.plain([], '這輪先不買。每天至少多 NT$10 的 Steam 餘額。',1000)[0],'這輪先不買')
    self.assertIn('沒查完',r.plain([],'Steam 暫停查詢',1000)[0])
    self.assertIn('現金利潤未知',r.plain(score(),'',1000)[0])

class Fixes(unittest.TestCase):
 def test_rate(self):
    c=cfg(); c['metrics'][N]=dict(active=30,volume=12000,cv=.08,jump=.01)
    lots={N:{str(i):20 for i in range(20)}}
    flow={N:([400]*7,[(40,20)],time.time(),r.PUBLIC)}
    c['cfg']['cashrate']=45; self.assertFalse(r.rank(lots,flow,1,c))
    c['cfg']['cashrate']=80; z=r.rank(lots,flow,1,c);self.assertEqual(z[0]['profit'],240)
 def test_empty_twice(self):
    with tempfile.TemporaryDirectory() as d, patch.object(r,'folder',Path(d)),patch.object(r,'free_scan',return_value=([],{N:([1]*7,[(4,10)],time.time(),r.PUBLIC)},'')),patch.object(r,'digest',return_value=True) as send:
        s=r.Session();s.lastmarket=time.time()
        for _ in range(2):s.scan(cfg())
        self.assertEqual(send.call_count,2)
 def test_overlap(self):
    import threading
    done=threading.Event()
    def scan(s,c,active,fx,started,ready):
        names=[N,'Recoil Case']
        c['metrics']={n:dict(active=30,volume=12000,cv=.08,jump=.01) for n in names}
        ready(N);self.assertTrue(done.wait(2));ready(names[1])
        return names,{n:([400]*7,[(40,20)],time.time(),r.PUBLIC) for n in names},''
    def fetch(url,key):
        if done.is_set():raise r.error.HTTPError('',403,'',{},None)
        done.set()
        return {'data':[dict(item=dict(market_hash_name=N),price=2000,type='buy_now',id=str(i)) for i in range(20)]}
    with tempfile.TemporaryDirectory() as d,patch.object(r,'folder',Path(d)),patch.object(r,'free_scan',scan),patch.object(r,'fetch',fetch),patch.object(r,'digest') as send,patch.object(r,'post'):
        s=r.Session();s.lastmarket=time.time();s.scan(cfg())
        self.assertTrue(s.block);self.assertIn(r.display(N),send.call_args.args[1])

class Orders(unittest.TestCase):
 def setUp(self):
    self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
    p=patch.object(r,'folder',Path(self.tmp.name));p.start();self.addCleanup(p.stop)
    self.c=cfg();self.c.update(tradeEnabled=True,key='mock')
    self.c['cfg']['cashrate']=80
    self.c['metrics'][N]=dict(active=30,volume=12000,cv=.08,jump=.01)
    lots={N:{str(i):20 for i in range(20)}}
    flow={N:([400]*7,[(40,20)],time.time(),r.PUBLIC)}
    self.row=r.rank(lots,flow,1,self.c)[0]
    self.rows=[dict(item=dict(market_hash_name=N),price=2000,type='buy_now',id=str(i)) for i in range(20)]
    self.balance=dict(user=dict(currency='USD',balance=40000))
 def verify(self):
    with patch.object(r,'fetch',side_effect=[self.rows,self.balance]) as send:
        ticket=r.preflight(self.row,self.c,1)
        self.assertEqual(send.call_count,2)
        return ticket
 def test_no_auto_retry(self):
    ticket=self.verify();self.assertEqual(ticket['total_price'],40000)
    with patch.object(r,'fetch',side_effect=TimeoutError) as send:
        self.assertIn('勿重送',r.send_order(ticket,'mock',N,400))
        self.assertRaises(FileExistsError,r.send_order,ticket,'mock',N,400)
        send.assert_called_once_with(r.BUY,ticket,'mock')
        self.assertNotIn('mock',(r.folder/'pending6.json').read_text())
 def test_price_change(self):
    self.rows[2]['price']+=1;self.assertRaises(ValueError,self.verify)
 def test_funds(self):
    self.balance['user']['balance']-=1;self.assertRaises(ValueError,self.verify)
 def test_expired(self):
    self.row['t']-=1000;self.assertRaises(ValueError,self.verify)
 def test_disabled(self):
    self.c['tradeEnabled']=False;self.assertRaises(ValueError,self.verify)
 def test_partial(self):
    x=r.lot(N,20,400,time.time(),'CSFloat',800)
    self.assertRaises(ValueError,r.sell_url,x,time.time())
    r.fill(x,4,160,x['unlock'])
    query=parse_qs(urlparse(r.sell_url(x,x['unlock'])).query)
    self.assertEqual(query['qty[0]'],['16']);self.assertEqual(query['items[0]'],[N])
    r.fill(x,16,640,x['unlock'])
    self.assertRaises(ValueError,r.sell_url,x,x['unlock'])
 def test_wallet_only(self):
    self.assertEqual(score()[0]['tone'],'黃')
    for capital in (1000,2000,3000):
        row=score(capital,10,15,50,days=[1000]*7)[0]
        self.assertLessEqual(row['cost'],capital*.25)
 def test_language(self):
    self.assertIn('貼紙',r.display(N));self.assertTrue(r.match('Revolution Case','革命'))
 def test_long_digest(self):
    with patch.object(r,'post',return_value=True) as send:
        r.digest(self.c,('line '*40+'\n')*20)
        self.assertGreater(send.call_count,1);self.assertTrue(all(len(a.args[2])<=1800 for a in send.call_args_list))
 def test_retries(self):
    self.c['hooks'][2]='https://discord.com/api/webhooks/'+'0'*18+'/'+'1'*45
    with patch.object(r,'fetch',side_effect=TimeoutError):
        self.assertFalse(r.post(self.c,2,'new'))
    path=next((r.folder/'retry6').glob('*.json'))
    self.assertNotIn(self.c['hooks'][2],path.read_text())
    with patch.object(r.time,'time',return_value=time.time()+130),patch.object(r,'fetch',return_value={'id':'321'}) as sent:
        r.retry_notices(self.c)
        self.assertEqual(sent.call_count,1)
        self.assertFalse(path.exists())
 def test_success(self):
    ticket=self.verify()
    with patch.object(r,'fetch',return_value={'success':True}) as send:
        self.assertIn('核對交付',r.send_order(ticket,'mock',N,400))
        self.assertEqual(send.call_count,1)
class Small(unittest.TestCase):
 def test_migration(self):
    old=dict(objective=10,minimum=30,daily=10,monthly=3500,cashrate=78)
    cfg6=r.saved_policy(old)
    self.assertEqual([cfg6[k] for k in old],[6,1,0,3500,78])
    self.assertEqual(r.saved_policy(dict(old,minimum=15))['daily'],10)
    self.assertEqual(r.saved_policy(dict(old,profile6='custom'))['minimum'],30)
 def test_small(self):
    for capital in (1000,2000,3000):
        c=cfg(capital);c['cfg']['cashrate']=80
        c['metrics'][N]=dict(active=30,volume=12000,cv=.08,jump=.01)
        flow={N:([400]*7,[(10,1)],time.time(),r.PUBLIC)}
        def check(price):return r.rank({N:{'1':price}},flow,1,c)
        self.assertEqual(check(7)[0]['profit'],1)
        self.assertFalse(check(7.01))
        self.assertFalse(check(9))
        c['cfg']['daily']=10
        self.assertFalse(check(7))
        c['cfg']['daily']=0;c['metrics'][N]['volume']=100
        self.assertFalse(check(7))
if __name__=='__main__':unittest.main()
