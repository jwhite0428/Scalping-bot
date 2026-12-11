import time, threading, json, math, requests, websocket
from datetime import datetime, timezone
from collections import deque
import pandas as pd
API='https://external-api.kalshi.com/trade-api/v2'
class Feed:
 def __init__(self):
  self.lock=threading.Lock(); self.bars=deque(maxlen=600); self.last=0; self.error='Connecting'; self.market={}; self.quote_time=0; self.market_error='Connecting'; self.last_trade_id=0
  threading.Thread(target=self.coinbase,daemon=True).start(); threading.Thread(target=self.kalshi,daemon=True).start()
 def coinbase(self):
  def message(ws,raw):
   try:
    d=json.loads(raw)
    if d.get('type')!='match': return
    t=int(datetime.fromisoformat(d['time'].replace('Z','+00:00')).timestamp()); p=float(d['price']); v=float(d['size']); i=int(d['trade_id'])
    with self.lock:
     if i<=self.last_trade_id: return
     self.last_trade_id=i
     if self.bars and t<self.bars[-1][0]: return
     if self.bars and t==self.bars[-1][0]:
      b=self.bars[-1]; b[2]=max(b[2],p); b[3]=min(b[3],p); b[4]=p; b[5]+=v
     else:
      if self.bars:
       prev=self.bars[-1]; gap=t-prev[0]
       if gap>30: self.bars.clear()
       else:
        for s in range(prev[0]+1,t): self.bars.append([s,prev[4],prev[4],prev[4],prev[4],0])
      self.bars.append([t,p,p,p,p,v])
     self.last=time.time(); self.error=''
   except Exception as e: self.error=str(e)
  while True:
   try:
    ws=websocket.WebSocketApp('wss://ws-feed.exchange.coinbase.com',on_open=lambda w:w.send(json.dumps({'type':'subscribe','product_ids':['BTC-USD'],'channels':['matches']})),on_message=message,on_error=lambda w,e:setattr(self,'error',str(e)))
    ws.run_forever(ping_interval=20,ping_timeout=10)
   except Exception as e: self.error=str(e)
   time.sleep(3)
 def kalshi(self):
  s=requests.Session(); m={}
  while True:
   try:
    now=time.time()
    if not m or close_time(m)<=now:
     r=s.get(API+'/markets',params={'series_ticker':'KXBTC15M','status':'open','limit':100},timeout=5); r.raise_for_status(); rows=r.json()['markets']; rows=[x for x in rows if close_time(x)>now and datetime.fromisoformat(x['open_time'].replace('Z','+00:00')).timestamp()<=now]; m=min(rows,key=close_time) if rows else {}
    else:
     r=s.get(API+'/markets/'+m['ticker'],timeout=5); r.raise_for_status(); m=r.json()['market']
    with self.lock: self.market=m; self.quote_time=time.time(); self.market_error='' if m else 'No active market'
   except Exception as e:
    with self.lock: self.market_error=str(e)
   time.sleep(2)
 def snapshot(self):
  with self.lock: return [x[:] for x in self.bars],self.last,dict(self.market),self.quote_time,self.error,self.market_error

def close_time(m):
 try: return datetime.fromisoformat(m['close_time'].replace('Z','+00:00')).timestamp()
 except: return 0

def quote(m,side,kind):
 try:
  k=side.lower()+'_'+kind; x=m.get(k+'_dollars'); p=float(x) if x is not None else float(m[k])/100
  return p if 0<p<1 else None
 except: return None

def indicators(bars):
 d=pd.DataFrame(bars,columns=['t','open','high','low','close','volume']); d['date']=pd.to_datetime(d.t,unit='s',utc=True)
 for n in (5,13,50): d[f'e{n}']=d.close.ewm(span=n,adjust=False).mean()
 change=d.close.diff(); up=change.clip(lower=0).ewm(alpha=1/7,adjust=False,min_periods=7).mean(); down=(-change.clip(upper=0)).ewm(alpha=1/7,adjust=False,min_periods=7).mean(); d['rsi']=100-100/(1+up/down.replace(0,float('nan'))); d.loc[(down==0)&(up>0),'rsi']=100; d.loc[(down==0)&(up==0),'rsi']=50
 return d

def signal(d,side):
 a=d.iloc[-1]; prev=d.iloc[-4]; hist=d.iloc[-21:-1]; bullish=side=='YES'; sign=1 if bullish else -1
 return {'EMA alignment': sign*(a.e5-a.e13)>0 and sign*(a.e13-a.e50)>0,'EMA slope':all(sign*(a[f'e{n}']-prev[f'e{n}'])>0 for n in (5,13,50)),'RSI momentum':(55<=a.rsi<=75 if bullish else 25<=a.rsi<=45),'Volume expansion':a.volume>0 and a.volume>hist.volume.mean()*1.3,'Breakout confirmed':a.close>hist.high.max() if bullish else a.close<hist.low.min(),'Candle momentum':int(((d.close-d.open).tail(5)*sign>0).sum())>=3}

def fee(n,p): return math.ceil(100*.07*n*p*(1-p)-1e-9)/100
