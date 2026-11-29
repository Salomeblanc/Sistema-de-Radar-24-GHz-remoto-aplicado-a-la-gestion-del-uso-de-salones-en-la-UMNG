import csv, matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
D='../archivos_fuente/'; O='../capturas/'
def load(f):
    rows=list(csv.reader(open(D+f)))[1:]
    return [float(r[0]) for r in rows],[[int(r[i+1]) for r in rows] for i in range(8)]
def val_at(t,c,x):
    v=c[0]
    for i,tt in enumerate(t):
        if tt<=x: v=c[i]
        else: break
    return v
def step(t,c,a,b):
    xs=[a];ys=[val_at(t,c,a)]
    for i,tt in enumerate(t):
        if a<tt<b: xs.append(tt);ys.append(c[i])
    xs.append(b);ys.append(ys[-1]);return xs,ys
def plot(t,ch,a,b,chs,names,title,fn,unit=1e6,ul='µs',ann=()):
    fig,ax=plt.subplots(len(chs),1,figsize=(13,1.05*len(chs)+1.3),sharex=True)
    for k,c in enumerate(chs):
        xs,ys=step(t,ch[c],a,b)
        ax[k].step([(x-a)*unit for x in xs],ys,where='post',color='#1f4e79',lw=1.1)
        ax[k].set_ylim(-0.3,1.55);ax[k].set_yticks([]);ax[k].set_ylabel(names[k],rotation=0,ha='right',va='center')
        for s in('top','right'):ax[k].spines[s].set_visible(False)
    for j,(x,txt,row) in enumerate(ann): ax[row].text((x-a)*unit,1.12+0.28*(j%2),txt,fontsize=8.5,color='#b00020',ha='left')
    [z.set_ylim(-0.3,1.85) for z in ax]
    ax[-1].set_xlabel(f'Tiempo ({ul})');fig.suptitle(title);fig.tight_layout();fig.savefig(O+fn,dpi=150);plt.close(fig)
# ---- SPI decode with byte timestamps
t,ch=load('LOG_SPI_NRF24L01_crudo_SaleaeLogic.csv');SCK,MO,MI,CS,CE=0,1,2,3,4
tx=[];cur=None
for i in range(1,len(t)):
    if ch[CS][i-1]==1 and ch[CS][i]==0: cur={'t':t[i],'e':[]}
    elif ch[CS][i-1]==0 and ch[CS][i]==1 and cur: cur['end']=t[i];tx.append(cur);cur=None
    elif cur and ch[SCK][i-1]==0 and ch[SCK][i]==1: cur['e'].append((t[i],ch[MO][i],ch[MI][i]))
def bytes_of(x):
    e=x['e'];out=[]
    for k in range(0,len(e)-7,8):
        mo=int(''.join(str(z[1]) for z in e[k:k+8]),2);mi=int(''.join(str(z[2]) for z in e[k:k+8]),2);out.append((e[k][0],mo,mi))
    return out
N=['SCK','MOSI','MISO','CSN','CE']
def asc(v): return chr(v) if 32<=v<127 else ''
# W_REGISTER CONFIG
x=[x for x in tx if bytes_of(x) and bytes_of(x)[0][1]==0x20][0];bb=bytes_of(x)
a=bb[0][0]-1.5e-6;b=bb[-1][0]+3e-6
plot(t,ch,a,b,[0,1,2,3],N[:4],'NRF24L01 – W_REGISTER CONFIG: MOSI 0x20 0x0E (PTX, CRC 2 B, PWR_UP) · MISO STATUS 0x0E','LOG_04_SPI_NRF24L01_W_REGISTER_CONFIG.png',
     ann=[(bb[0][0],'0x20',1),(bb[1][0],'0x0E',1),(bb[0][0],'STATUS 0x0E',2),(bb[1][0],'0x00',2)])
# W_TX_PAYLOAD first 5 bytes
x=[x for x in tx if bytes_of(x) and bytes_of(x)[0][1]==0xA0][0];bb=bytes_of(x)
a=bb[0][0]-1e-6;b=bb[4][0]+2.3e-6
ann=[(bb[0][0],'0xA0 (W_TX_PAYLOAD)',1)]+[(bb[k][0],f"0x{bb[k][1]:02X} '{asc(bb[k][1])}'",1) for k in range(1,5)]+[(bb[0][0],'STATUS 0x0E',2)]
plot(t,ch,a,b,[0,1,2,3],N[:4],'NRF24L01 – W_TX_PAYLOAD: inicio de la carga útil "S56F64CF6" (consulta del nodo admin)','LOG_02_SPI_NRF24L01_W_TX_PAYLOAD_zoom.png',ann=ann)
print('payload tx dur us',(x['end']-x['t'])*1e6, 'clock bytes', len(bb))
# CE pulse
ce=[t[i] for i in range(1,len(t)) if ch[CE][i]!=ch[CE][i-1]]
a=ce[1]-20e-6;b=ce[2]+20e-6
plot(t,ch,a,b,[3,4],['CSN','CE'],f'NRF24L01 – pulso CE de transmisión: {(ce[2]-ce[1])*1e6:.1f} µs (mínimo 10 µs)','LOG_03_SPI_NRF24L01_pulso_CE_TX.png')
# R_RX_PAYLOAD
x=[x for x in tx if bytes_of(x) and bytes_of(x)[0][1]==0x61][0];bb=bytes_of(x)
a=bb[0][0]-1e-6;b=bb[4][0]+2.3e-6
ann=[(bb[0][0],'0x61 (R_RX_PAYLOAD)',1),(bb[0][0],f'STATUS 0x{bb[0][2]:02X} (RX_DR)',2)]+[(bb[k][0],f"0x{bb[k][2]:02X} '{asc(bb[k][2])}'",2) for k in range(1,5)]
plot(t,ch,a,b,[0,1,2,3],N[:4],'NRF24L01 – R_RX_PAYLOAD: respuesta del nodo del salón "R56F64CF6:1:0:A:D:?:…"','LOG_07_SPI_NRF24L01_R_RX_PAYLOAD_respuesta.png',ann=ann)
# ---- I2C zoom with labels
t,ch=load('LOG_I2C_OLED_crudo_SaleaeLogic.csv')
a=0.16654;b=a+0.00075
plot(t,ch,a,b,[0,1],['SDA','SCL'],'OLED SSD1306 – START · 0x78 (dir. 0x3C + W) · ACK · 0x80 (control: comando) · ACK · 0x21 (rango de columnas) · ACK · STOP','LOG_06_I2C_OLED_direccion_0x3C_zoom.png',
     ann=[(a+0.00001,'START',0),(a+0.00004,'0x78  →  dir. 0x3C, W',0),(a+0.00027,'0x80',0),(a+0.00048,'0x21',0),(a+0.0007,'STOP',0)])
print('ok')
