"""صوت الريلز كامل مولّد بالكود (بدون موسيقى محمية). python3 audio.py out.wav — النبض 120BPM."""
import sys,wave,numpy as np
SR=48000;D=26.5;N=int(SR*D);mix=np.zeros((N,2));rng=np.random.default_rng(4)
T=lambda d:np.arange(int(SR*d))/SR
def put(x,t,g=1,pan=0):
    i=int(t*SR);x=x[:max(0,N-i)]
    mix[i:i+len(x),0]+=x*g*min(1,1-pan);mix[i:i+len(x),1]+=x*g*min(1,1+pan)
def noise(d,lo,hi):
    n=int(SR*d);f=np.fft.rfft(rng.standard_normal(n));q=np.fft.rfftfreq(n,1/SR);f*=np.exp(-(np.log(np.maximum(q,1)/np.sqrt(lo*hi))/np.log(hi/lo)*1.7)**2)
    x=np.fft.irfft(f,n);return x/np.abs(x).max()
def tick(hi):t=T(.06);return (np.sin(2*np.pi*(2600 if hi else 1900)*t)*np.exp(-t*140)+.5*noise(.06,3000,9000)*np.exp(-t*260))
def kick():t=T(.28);return np.sin(2*np.pi*(48*t+95/28*(1-np.exp(-28*t))))*np.exp(-t*13)
def clap():t=T(.18);return noise(.18,900,4500)*np.exp(-t*28)
def hat():t=T(.05);return noise(.05,7000,15000)*np.exp(-t*90)
def mar(f,d=.5):t=T(d);return (np.sin(2*np.pi*f*t)*np.exp(-t*8)+.35*np.sin(2*np.pi*f*3.93*t)*np.exp(-t*26))*np.minimum(1,t*600)
def bass(f,d=.3):t=T(d);return np.tanh(1.8*(np.sin(2*np.pi*f*t)+.35*np.sin(4*np.pi*f*t)))*np.exp(-t*6)*np.minimum(1,t*300)
def ding():t=T(1);return sum(a*np.sin(2*np.pi*f*t)*np.exp(-t*k)for f,a,k in((1318,1,5),(1976,.6,7),(3951,.2,12)))*np.minimum(1,t*900)
def whoosh(d=.35):t=T(d)/d;return noise(d,500,5000)*np.sin(np.pi*t)**2
def pop():t=T(.09);return np.sin(2*np.pi*(380*t+3200*t*t))*np.exp(-t*38)
def boom():t=T(1.3);return np.tanh(2*np.sin(2*np.pi*(38*t+60/9*(1-np.exp(-9*t))))*np.exp(-t*3.2))
def click():t=T(.05);return noise(.05,1500,7000)*np.exp(-t*170)+.6*np.sin(2*np.pi*240*t)*np.exp(-t*110)
m=lambda n:440*2**((n-69)/12)
for i in range(int(D*2)):                       # التكّة: ساعة طول الفيديو
    t=i/2;put(tick(i%2==0),t,.3 if not 9.5<=t<13.5 else .55,.25 if i%2 else -.25)
riff=[62,None,69,65,None,67,65,62,60,None,67,64,None,65,64,60]
def groove(a,b,full):
    for i in range(int(round((b-a)*4))):
        t=a+i/4;n=riff[i%16]
        if n:put(mar(m(n+12)),t,.2,.3*(-1)**i)
        if i%2==0:put(kick(),t,.6 if full or i%4==0 else 0)
        if full and i%4==2:put(clap(),t,.28)
        if full and i%2:put(hat(),t,.12)
        if i%4 in(0,3):put(bass(m([38,38,36,36][(i//4)%4])),t,.34)
groove(0,5,False);groove(5,9.5,True);groove(19.5,26.5,True)
for i in range(16):put(hat(),7.5+i/8,.08+.01*i)
r=T(2.4);k=r/2.4;put(np.sin(2*np.pi*(180*r+230*r*r/2))*k**2*.5+noise(2.4,1500,9000)*k**2.5,7.1,.28)
put(click(),.22,.6);put(ding(),3,.33);put(click(),4.35,.5);put(whoosh(.5),4.5,.4)
for t in(6,7,7.5,7.75,8):put(whoosh(.24),t-.06,.45,.3)
for i in range(20):put(pop(),7.4+i*.1,.1,rng.uniform(-.7,.7))
put(click(),9.5,1);put(kick(),9.5,.5)            # قفل الجوال: صمت
put(boom(),11.75,.6);put(boom(),12.25,.8)
d=T(6);e=np.minimum(1,d)*np.minimum(1,(6-d)*4);put((np.sin(2*np.pi*73.4*d)+.6*np.sin(2*np.pi*110.3*d)+.3*np.sin(2*np.pi*174.6*d))*e,13.5,.09)
for t,n in((13.5,74),(13.9,77),(15.25,72),(15.5,69),(16.1,65),(17.25,74),(18.2,70)):put(mar(m(n),.9),t,.3)
for t in(14.75,16.9,19.32):put(pop(),t+.05,.22)
g=T(1.4);put(np.sin(2*np.pi*(620*g-160*g*g))*np.exp(-g*1.6)*np.minimum(1,g*8),15.5,.12)
put(ding(),17.3,.3,.5);put(whoosh(1.2),17.6,.3,-.2)
put(whoosh(.4),19.2,.5);put(boom(),19.5,.45);put(clap(),19.5,.4)
for t in(1,3.25,8.5,20.3,22.5,23.5):put(pop(),t,.3)
x=np.tanh(mix*1.15);x*=.8/np.abs(x).max()
f=int(.008*SR);x[-f:]*=np.linspace(1,0,f)[:,None]
w=wave.open(sys.argv[1],'wb');w.setnchannels(2);w.setsampwidth(2);w.setframerate(SR);w.writeframes((x*32767).astype('<i2').tobytes())
