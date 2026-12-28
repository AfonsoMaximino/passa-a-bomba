# Grava as falas de guiao.txt com a voz portuguesa "tugão" (Piper, dados CC0) e junta tudo em public/voz.mp3 e public/voz.json.
# Cada fala é gravada várias vezes; um verificador de fala fica com a que se percebe melhor.
import glob,re,json,difflib,unicodedata,subprocess,sys,numpy as np,soundfile as sf,sherpa_onnx as S,parselmouth as pm
from parselmouth.praat import call
from concurrent.futures import ProcessPoolExecutor
from piper import PiperVoice,SynthesisConfig
SR=22050;W=glob.glob('sherpa-onnx-nemo*/')[0]
limpo=lambda t:re.sub(r'\s+([,.!?])',r'\1',re.sub(r'\s+',' ',re.sub(r'[|/~+]+',' ',t))).strip()
nz=lambda t:re.sub(r'[^a-z0-9]','',unicodedata.normalize('NFD',t.lower()).encode('ascii','ignore').decode()).replace('1','um').replace('2','dois')
V=R=None
def prepara():
 global V,R
 V=PiperVoice.load(glob.glob('vits-piper*/*.onnx')[0]);R=S.OfflineRecognizer.from_transducer(encoder=W+'encoder.int8.onnx',decoder=W+'decoder.int8.onnx',joiner=W+'joiner.int8.onnx',tokens=W+'tokens.txt',model_type='nemo_transducer',num_threads=1)
def nota(a,x):
 s=R.create_stream();s.accept_waveform(SR,np.concatenate([np.zeros(4000),a,np.zeros(6000)]).astype(np.float32));R.decode_stream(s);return difflib.SequenceMatcher(None,nz(x),nz(s.result.text)).ratio()
def anima(a,ex,tom,ac):
 # voz de apresentador: tom mais alto, altos e baixos maiores e ênfase nas sílabas fortes. Devolve também o movimento em semitons
 s=pm.Sound(a,SR);m=call(s,'To Manipulation',.01,70,420);t=call(m,'Extract pitch tier');n=call(t,'Get number of points')
 if n<4:return a,0
 X,F=(np.array([call(t,c,i) for i in range(1,n+1)]) for c in('Get time from index','Get value at index'));md=np.exp(np.mean(np.log(F)));N=np.clip(md*(F/md)**ex*2**(tom/12),85,400);q=call('Create PitchTier','q',0,s.duration)
 for x,f in zip(X,N):call(q,'Add point',float(x),float(f))
 call([q,m],'Replace pitch tier');b=call(m,'Get resynthesis (overlap-add)').values[0];g=np.interp(np.arange(len(b))/SR,X,(F/md)**ac);k=1323
 return b*np.convolve(np.pad(g,k,'edge'),np.ones(2*k+1)/(2*k+1),'valid'),float(np.std(12*np.log2(N)))
def grava(j):
 id,t=j
 if V is None:prepara()
 o=[];N=[];P=t.split('||')
 for i,x in enumerate(P):
  v,ex,tom,ac=(.93,1.2,-.5,.4) if x.strip()[0]=='~' else (1.08,1.4,2,.6);x=limpo(x);m=(-1,)
  for k in range(10):
   a=np.concatenate([c.audio_float_array for c in V.synthesize(x,SynthesisConfig(length_scale=1/v,noise_scale=.75 if k%2 else .62,noise_w_scale=.9))]).astype(float)
   w=np.where(np.abs(a)>.004)[0];a,mv=anima(a[max(0,w[0]-900):w[-1]+1500],ex,tom,ac);a=a.copy();a[:60]*=np.linspace(0,1,60);a[-400:]*=np.linspace(1,0,400)
   q=nota(a,x);Q=min(q,.96)+min(.1,mv*.014)
   if Q>m[0]:m=(Q,a,q)
   if k>2 and m[2]>.93 or k>5 and m[2]>.85:break
  N.append(m[2]);o+=[m[1]/np.abs(m[1]).max()*.85,np.zeros(int(SR*(.3 if i+1<len(P) else 0)))]
 f=f'/tmp/{id}.wav';sf.write(f,np.concatenate(o),SR)
 # timbre de estúdio
 subprocess.run(['ffmpeg','-y','-v','error','-i',f,'-af','highpass=f=75,equalizer=f=170:t=q:w=1:g=2.5,equalizer=f=380:t=q:w=1.2:g=-2,equalizer=f=3200:t=q:w=1:g=3,acompressor=threshold=-20dB:ratio=3:attack=6:release=120:makeup=4dB,apad=pad_dur=0.12,aecho=0.9:0.5:23|41:0.07|0.05,alimiter=limit=0.9','-ar',str(SR),'-ac','1',f+'.x.wav'],check=True)
 a,_=sf.read(f+'.x.wav');print(id,round(min(N),2),flush=True);return id,a/np.sqrt(np.mean(a[np.abs(a)>.02]**2))*.15,min(N)
# ---- efeitos: palmas, música, tambores ----
rng=np.random.default_rng(7);T=lambda d:np.arange(int(d*SR))/SR;M=lambda n:440*2**((n-69)/12)
def bp(x,lo,hi):
 X=np.fft.rfft(x);f=np.fft.rfftfreq(len(x),1/SR);return np.fft.irfft(X/(1+(lo/np.maximum(f,1))**4)/(1+(f/hi)**6),len(x))
def poe(o,a,p):
 i=int(p*SR);a=a[:max(0,len(o)-i)];o[i:i+len(a)]+=a
def pr(d,dec,lo,hi):return bp(rng.normal(size=int(d*SR)),lo,hi)*np.exp(-T(d)/dec)
def bombo():x=T(.3);return np.sin(2*np.pi*(55*x+9*(1-np.exp(-x*22))))*np.exp(-x*13)*1.3
def nota_(f,d,g):
 x=T(d);v=1+.004*np.sin(2*np.pi*5.5*x)*np.minimum(1,x/.2);a=sum(k*np.sin(2*np.pi*f*(i+1)*np.cumsum(v)/SR) for i,k in enumerate((1,.5,.32,.2,.12,.07)));return a*np.minimum(1,x/.012)*np.exp(-x*1.3/d)*np.clip((d-x)/.04,0,1)*g
def palmas(d=3.4):
 o=np.zeros(int(d*SR)+3000)
 for _ in range(26):
  r=rng.uniform(4.2,6.6);p=rng.uniform(0,.3);c=rng.uniform(900,2300);g=rng.uniform(.3,1);k=bp(rng.normal(size=900),c*.6,c*1.7)*np.exp(-np.arange(900)/rng.uniform(90,170));k/=np.abs(k).max()
  while p<d:
   i=int(p*SR);o[i:i+900]+=k*g*rng.uniform(.6,1);p+=1/r*rng.uniform(.85,1.15)
 o=o[:int(d*SR)];x=T(d);return o*np.minimum(1,x/.35)*np.clip((d-x)/1.1,0,1)
def viva():
 # a plateia em festa: palmas com assobios
 o=palmas(4.2)
 for p,a,b,d in((.3,1500,2700,.5),(.75,1900,2900,.35),(1.25,1700,3000,.6),(2.1,1600,2600,.45)):
  x=T(d);f=a+(b-a)*np.sin(np.pi*np.minimum(1,x/d*1.15))**.7;poe(o,np.sin(2*np.pi*np.cumsum(f)/SR)*np.sin(np.pi*x/d)**.5*2.2,p)
 return o
def jingle():
 b=.17;o=np.zeros(int(3.1*SR))
 for p,n,l in((0,67,1),(1,67,1),(2,72,2),(4,76,1),(5,74,1),(6,72,1),(7,76,1),(8,79,5)):
  for k,g in((0,.5),(-12,.3)):poe(o,nota_(M(n+k),l*b*1.15,g),p*b)
 for p,c in((0,(48,60,64)),(2,(48,60,64)),(4,(53,60,65)),(6,(55,59,65)),(8,(48,60,67,76))):
  for n in c:poe(o,nota_(M(n),b*(5 if p==8 else 1.7),.22),p*b)
 for i in range(8):poe(o,pr(.15,.05,1200,7000)*1.2 if i%2 else bombo()*.8,i*b)
 poe(o,bombo(),8*b);poe(o,pr(1.4,.4,3500,10000)*1.3,8*b);return o
def tambor(d=2.6):
 o=np.zeros(int((d+1)*SR));p=0
 while p<d:poe(o,pr(.09,.028,180,3800)*(.35+.65*p/d)*rng.uniform(.8,1),p);p+=.043
 poe(o,bombo()*1.6,d);poe(o,pr(.95,.3,3000,10000)*1.4,d);return o
def pum():
 o=np.zeros(int(1.3*SR));poe(o,pr(.18,.05,150,3000)*1.6,0);poe(o,bombo(),.17);poe(o,bombo()*1.1,.36);poe(o,pr(.9,.25,3500,10000)*1.5,.37);return o
if __name__=='__main__':
 G={};J=[]
 for l in open('voz/guiao.txt',encoding='utf8'):
  if l[0]=='#' or ': ' not in l:continue
  g,t=l.strip().split(': ',1);J.append((g+str(len(G.setdefault(g,[]))),t));G[g].append(limpo(t))
 if len(sys.argv)>1:J=J[:int(sys.argv[1])]
 with ProcessPoolExecutor(int(sys.argv[2]) if len(sys.argv)>2 else 4) as e:C=list(e.map(grava,J))
 tab={};o=[np.zeros(int(.3*SR))];pos=.3
 for id,a in [c[:2] for c in C]+[(n,f()/1) for n,f in(('palmas',palmas),('viva',viva),('jingle',jingle),('tambor',tambor),('pum',pum))]:
  if id in('palmas','viva','jingle','tambor','pum'):a=a/np.abs(a).max()*.55
  k=int(.28*SR);tab[id]=[round(pos,3),round(len(a)/SR,2)];o+=[a,np.zeros(k)];pos+=(len(a)+k)/SR
 sf.write('/tmp/voz.wav',np.tanh(np.concatenate(o)),SR);subprocess.run(['ffmpeg','-y','-v','error','-i','/tmp/voz.wav','-c:a','libmp3lame','-b:a','56k','-ac','1','public/voz.mp3'],check=True)
 json.dump({'t':tab,'x':G},open('public/voz.json','w',encoding='utf8'),ensure_ascii=False,separators=(',',':'))
 print(len(tab),'clips',round(pos),'s; nitidez média',round(np.mean([c[2] for c in C]),3))
