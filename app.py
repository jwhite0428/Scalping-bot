import streamlit as st
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import pandas as pd
import time, math, sqlite3, os, html
from engine import Feed, indicators, signal, quote, close_time, fee, API
import requests
st.set_page_config(page_title='SENTINEL SCALP AI',page_icon='📡',layout='centered')
st.markdown('''<style>.block-container{max-width:650px;padding:1.2rem .85rem 2rem} [data-testid="stMetric"]{background:#111b29;border:1px solid #26354a;border-radius:12px;padding:10px} [data-testid="stMetricValue"]{font-size:1.5rem;color:#f5f7fa} .stApp{background:#080e18} h1,h2,h3{letter-spacing:-.04em} .signal{border:1px solid #26354a;background:#111b29;border-radius:14px;padding:14px;margin:6px 0}.muted{color:#a0aec0;font-size:12px}
:root {color-scheme:dark;}
.stApp, [data-testid="stAppViewContainer"], [data-testid="stHeader"] {background:#080e18!important;color:#f5f7fa!important;}
.stApp h1,.stApp h2,.stApp h3,.stApp p,.stApp label,.stApp summary,.stApp [data-testid="stMarkdownContainer"],.stApp [data-testid="stMetricLabel"],.stApp [data-testid="stMetricValue"],.stApp [data-testid="stCaptionContainer"] {color:#f5f7fa!important;}
.stApp [data-testid="stCaptionContainer"] p {color:#b7c5d8!important;}
.stApp [data-testid="stExpander"] details {background:#111b29!important;border-color:#35465c!important;}
.stApp [data-testid="stExpander"] summary svg {fill:#d7e1ee!important;color:#d7e1ee!important;}
.stApp button {background:#18263a!important;color:#f5f7fa!important;border-color:#35465c!important;}
.stApp button p {color:#f5f7fa!important;}
.stApp [data-testid="stAlert"] {background:#17283e!important;color:#dbeafe!important;}
.stApp [data-testid="stAlert"] p {color:#dbeafe!important;}
.stApp [data-testid="stMetric"] {color:#f5f7fa!important;}
.stApp h1 {font-size:clamp(1.55rem,6vw,2.15rem)!important;line-height:1.1!important;}
@media(max-width:600px){.block-container{padding-top:1rem!important;padding-left:.7rem!important;padding-right:.7rem!important;} .stApp [data-testid="stMetricValue"]{font-size:1.3rem!important;}}
.stApp [data-testid="stMetricLabel"] *, .stApp [data-testid="stHeading"] *, .stApp [data-testid="stMarkdownContainer"] p, .stApp [data-testid="stCaptionContainer"] * {color:#e2e8f0!important;}
</style>''',unsafe_allow_html=True)
@st.cache_resource
def feed(): return Feed()
f=feed()
DB='scalp_history.sqlite'
def db():
 c=sqlite3.connect(DB,timeout=10); c.execute('CREATE TABLE IF NOT EXISTS trades(id INTEGER PRIMARY KEY, ticker TEXT, side TEXT, started REAL, entry REAL, qty INTEGER, spot REAL, ended REAL, exit REAL, pnl REAL, reason TEXT)'); return c
with db() as c: pass
st.title('SENTINEL SCALP AI')
st.caption('V1.3 • BTC • 1-second analysis • PAPER ONLY')
with st.expander('Settings & controls'):
 auto=st.toggle('Automatic $10 paper entries',value=False); tp=st.slider('Take profit (¢)',4,20,10); sl=st.slider('Stop loss (¢)',3,15,6); maxhold=st.slider('Maximum hold (seconds)',15,120,60); mode=st.selectbox("Entry mode",["Active scalp","Original strict"],index=0); minscore=st.slider("Minimum conditions",3,6,4 if mode=="Active scalp" else 6); st.caption("Unlimited entries per market • one open position • fresh setup required"); cooldown=st.slider("Cooldown after exit (seconds)",5,60,5); st.caption('Scores are heuristic, not probabilities. Fees estimated at general taker rate. No live orders.')
@st.fragment(run_every='1s')
def live():
 bars,last,m,qt,err,merr=f.snapshot(); now=time.time(); fresh=now-last<5 and not err; qfresh=now-qt<7 and not merr and close_time(m)>now and m.get('status') in ('active','open'); remaining=max(0,int(close_time(m)-now)); ticker=m.get('ticker',''); strike=m.get('floor_strike') or m.get('functional_strike')
 st.caption(('🟢 BTC live' if fresh else '🔴 BTC feed stale / connecting')+'  •  '+('🟢 Kalshi live' if qfresh else '🔴 Kalshi unavailable'))
 if err: st.caption('BTC: '+err)
 if merr: st.caption('Kalshi: '+merr)
 with db() as c: pos=c.execute('SELECT id,ticker,side,started,entry,qty,spot FROM trades WHERE ended IS NULL ORDER BY id LIMIT 1').fetchone()
 if len(bars)<55: st.info(f'Warming up indicators: {len(bars)}/55 seconds. No entry signals yet.')
 d=indicators(bars) if bars else None
 if d is not None:
  st.markdown(f'<div class="muted">Bitcoin price · Coinbase BTC-USD</div><h2 style="margin:0">${d.close.iloc[-1]:,.2f}</h2>',unsafe_allow_html=True)
  fig=make_subplots(rows=3,cols=1,shared_xaxes=True,row_heights=[.70,.13,.17],vertical_spacing=.025)
  x=d.tail(100); fig.add_trace(go.Candlestick(x=x.date,open=x.open,high=x.high,low=x.low,close=x.close,increasing_line_color='#30ce91',decreasing_line_color='#f05c66',name='BTC'),row=1,col=1)
  for n,color in [(5,'#ffa726'),(13,'#b27aff'),(50,'#448aff')]: fig.add_trace(go.Scatter(x=x.date,y=x[f'e{n}'],name=f'EMA {n}',line=dict(color=color,width=1.6)),row=1,col=1)
  fig.add_trace(go.Bar(x=x.date,y=x.volume,marker_color=['#30ce91' if a>=b else '#f05c66' for a,b in zip(x.close,x.open)],name='Volume'),row=2,col=1); fig.add_trace(go.Scatter(x=x.date,y=x.rsi,line=dict(color='#ffa726'),name='RSI 7'),row=3,col=1)
  for y in (45,55): fig.add_hline(y=y,line_dash='dot',line_color='#52627a',row=3,col=1)
  if pos and pos[3]>=x.t.iloc[0]: fig.add_trace(go.Scatter(x=[pd.to_datetime(pos[3],unit='s',utc=True)],y=[pos[6]],mode='markers+text',text=[pos[2]+' ENTRY'],textposition='bottom center',marker=dict(symbol='triangle-up' if pos[2]=='YES' else 'triangle-down',size=13,color='#30ce91' if pos[2]=='YES' else '#f05c66'),name='Entry'),row=1,col=1)
  fig.update_layout(height=365,margin=dict(l=5,r=5,t=8,b=5),paper_bgcolor='#080e18',plot_bgcolor='#0c1421',template='plotly_dark',font_color='#d7e1ee',xaxis_rangeslider_visible=False,showlegend=False); fig.update_xaxes(showgrid=False,tickfont=dict(color='#b7c5d8',size=10)); fig.update_yaxes(gridcolor='#202d3e',side='right',tickfont=dict(color='#b7c5d8',size=10)); fig.update_yaxes(range=[0,100],row=3,col=1); st.plotly_chart(fig,use_container_width=True,config={'displayModeBar':False})
 st.caption(f'{ticker or "No active market"} • Strike: {strike if strike is not None else "Unavailable"}')
 if m.get('yes_sub_title'): st.caption(m['yes_sub_title'])
 if len(bars)<55: return
 closed=d[d.t<int(now)]; 
 if len(closed)<54: return
 checks={s:signal(closed,s) for s in ('YES','NO')}; scores={s:sum(v.values()) for s,v in checks.items()}; side=max(scores,key=scores.get); score=scores[side]; a=quote(m,side,'ask'); b=quote(m,side,'bid'); spread_limit=.03 if mode=='Active scalp' else .02; spread_ok=a is not None and b is not None and 0<=a-b<=spread_limit+0.000001; qty=math.floor(10/a) if a else 0
 active=mode=='Active scalp'
 with db() as c:
  count=c.execute('SELECT COUNT(*) FROM trades WHERE ticker=?',(ticker,)).fetchone()[0]
  last_exit=c.execute('SELECT MAX(ended) FROM trades').fetchone()[0]
  any_open=c.execute('SELECT 1 FROM trades WHERE ended IS NULL').fetchone()
 cooldown_ok=last_exit is None or now-last_exit>=cooldown
 fast_aligned=(closed.e5.iloc[-1]>closed.e13.iloc[-1]) if side=='YES' else (closed.e5.iloc[-1]<closed.e13.iloc[-1])
 trigger=checks[side]['Breakout confirmed'] or (active and fast_aligned and checks[side]['Candle momentum'] and checks[side]['RSI momentum'])
 trend_ok=fast_aligned if active else checks[side]['EMA alignment']
 gates={'Fresh BTC and Kalshi feeds':fresh and qfresh,'Spread acceptable':spread_ok,'Time window':(90<=remaining<=870 if active else 120<=remaining<=720),'Contract price':a is not None and (.20<=a<=.80 if active else .35<=a<=.65),'Minimum score':score>=minscore and scores['YES']!=scores['NO'],'Trend':trend_ok,'Entry trigger':trigger,'Cooldown':cooldown_ok,'No open position':not any_open,'Valid size':qty>0}
 # A new directional setup must appear after the previous exit. Do not recycle
 # a continuously true signal. Store the latest consumed/reset state in SQLite.
 with db() as c:
  c.execute('CREATE TABLE IF NOT EXISTS setup_state(ticker TEXT PRIMARY KEY, consumed_side TEXT, reset_seen INTEGER NOT NULL DEFAULT 0)')
  state=c.execute('SELECT consumed_side,reset_seen FROM setup_state WHERE ticker=?',(ticker,)).fetchone()
  directional=score>=minscore and scores['YES']!=scores['NO'] and trend_ok and trigger
  if state and not any_open and fresh and (not directional or side!=state[0]):
   c.execute('UPDATE setup_state SET reset_seen=1 WHERE ticker=?',(ticker,)); state=(state[0],1)
 gates['Fresh setup']=state is None or bool(state[1])
 ready=all(gates.values())

 status=f'{side} ENTRY CANDIDATE' if ready else f'{side} SCALP FORMING' if score>=4 and fresh else 'WAIT • NO CONFIRMED SETUP'
 color='#30ce91' if ready else '#e6bb55'; st.markdown(f'<div class="signal"><b style="color:{color}">{status}</b><div class="muted">Signal strength · not win probability</div><h2>{round(score/6*100)}/100</h2></div>',unsafe_allow_html=True); st.progress(score/6)
 for k,v in checks[side].items(): st.write(('✅' if v else '▫️')+' '+k)
 st.write(('✅' if spread_ok else '▫️')+f' Contract spread ≤ {spread_limit*100:.0f}¢'); st.caption(f'{count} entries this market · Unlimited · {mode}'); st.caption('Entry blockers: '+(', '.join(k for k,v in gates.items() if not v) or 'None'))
 def fmt(v): return f'{v*100:.1f}¢' if v is not None else '—'
 # Track positions at actual quoted bid; no invented fills or prices.
 if pos:
  id,pt,ps,started,entry,n,spot=pos; pm=m if pt==ticker else {}; pb=quote(pm,ps,'bid') if qfresh and pt==ticker else None; reason=None
  if pt!=ticker or remaining==0:
   try:
    r=requests.get(API+'/markets/'+pt,timeout=3); r.raise_for_status(); result=r.json()['market'].get('result');
    if result in ('yes','no'): pb=float(result==ps.lower()); reason='Settlement'
   except: pass
  elif pb is not None:
   if pb>=entry+tp/100: reason='Take profit'
   elif pb<=entry-sl/100: reason='Stop loss'
   elif now-started>=maxhold: reason='Time exit'
   elif fresh and scores.get('NO' if ps=='YES' else 'YES',0)>=4: reason='Momentum reversal'
  st.markdown(f'**OPEN PAPER POSITION · {ps}**'); a=entry; b=pb; side=ps
  if reason and pb is not None:
   net=n*(pb-entry)-fee(n,entry)-(0 if reason=='Settlement' else fee(n,pb));
   with db() as c: c.execute('UPDATE trades SET ended=?,exit=?,pnl=?,reason=? WHERE id=? AND ended IS NULL',(now,pb,net,reason,id))
   st.toast(f'EXIT: {reason} | ${net:+.2f}'); st.session_state['last_alert']=f'EXIT {reason} ${net:+.2f}'
  elif pb is None: st.warning('Exit quote unavailable; waiting for fresh quote or settlement.')
  else: st.caption(f'Position P&L after estimated fees: ${n*(pb-entry)-fee(n,entry)-fee(n,pb):+.2f}')
 elif ready:
  manual=st.button('Log $10 paper entry',key='entry') if not auto else False
  if auto or manual:
   with db() as c:
    c.execute('BEGIN IMMEDIATE'); exists=c.execute('SELECT 1 FROM trades WHERE ended IS NULL').fetchone(); prevexit=c.execute('SELECT MAX(ended) FROM trades').fetchone()[0]; state_now=c.execute('SELECT reset_seen FROM setup_state WHERE ticker=?',(ticker,)).fetchone(); exists=exists or (state_now is not None and not state_now[0]) or (prevexit is not None and now-prevexit<cooldown)
    if not exists: c.execute('INSERT INTO trades(ticker,side,started,entry,qty,spot) VALUES(?,?,?,?,?,?)',(ticker,side,now,a,qty,float(closed.close.iloc[-1]))); c.execute('INSERT OR REPLACE INTO setup_state(ticker,consumed_side,reset_seen) VALUES(?,?,0)',(ticker,side)); st.toast(f'{side} PAPER ENTRY at {fmt(a)}'); st.session_state['last_alert']=f'{side} ENTRY {fmt(a)}'
 c1,c2=st.columns(2); c1.metric('Contract entry',fmt(a)); c2.metric('Current exit bid',fmt(b)); c1.metric('Take profit',fmt(min(.99,a+tp/100)) if a else '—'); c2.metric('Stop loss',fmt(max(.01,a-sl/100)) if a else '—'); c1.metric('RSI 7',f'{closed.rsi.iloc[-1]:.1f}'); c2.metric('Time remaining',f'{remaining//60:02}:{remaining%60:02}')
 st.caption(st.session_state.get('last_alert','No entry or exit alert yet.'))
 with db() as c: h=pd.read_sql_query('SELECT * FROM trades ORDER BY id DESC',c)
 done=h[h.ended.notna()] if not h.empty else h
 st.subheader('Paper performance'); c1,c2=st.columns(2); c1.metric('Net P&L',f'${done.pnl.sum():+.2f}' if not done.empty else '$0.00'); c2.metric('Win rate',f'{(done.pnl>0).mean()*100:.1f}%' if not done.empty else '—'); st.caption(f'{len(done)} completed trades • simulated fills • unlimited entries per market')
 if not h.empty: st.dataframe(h[['ticker','side','entry','qty','exit','pnl','reason']],hide_index=True,use_container_width=True); st.download_button('Download trade CSV',h.to_csv(index=False),'scalp_trades.csv','text/csv')
live()
