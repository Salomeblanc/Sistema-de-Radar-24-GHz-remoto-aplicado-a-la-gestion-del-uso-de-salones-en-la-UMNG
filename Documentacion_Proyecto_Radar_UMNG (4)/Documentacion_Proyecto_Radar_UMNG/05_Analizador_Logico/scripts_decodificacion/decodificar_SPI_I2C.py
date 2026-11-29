import csv,sys
D='../archivos_fuente/';O='../archivos_fuente/'
rows=list(csv.reader(open(D+'LOG_SPI_NRF24L01_crudo_SaleaeLogic.csv')))[1:]
t=[float(r[0]) for r in rows];ch=[[int(r[i+1]) for r in rows] for i in range(8)]
SCK,MO,MI,CS,CE=0,1,2,3,4;tx=[];cur=None
for i in range(1,len(t)):
    if ch[CS][i-1]==1 and ch[CS][i]==0: cur={'t':t[i],'e':[]}
    elif ch[CS][i-1]==0 and ch[CS][i]==1 and cur: cur['end']=t[i];tx.append(cur);cur=None
    elif cur and ch[SCK][i-1]==0 and ch[SCK][i]==1: cur['e'].append((ch[MO][i],ch[MI][i]))
CMD={0xFF:'NOP (leer STATUS)',0xA0:'W_TX_PAYLOAD',0x61:'R_RX_PAYLOAD',0xE1:'FLUSH_TX',0xE2:'FLUSH_RX'}
REG={0x00:'CONFIG',0x07:'STATUS',0x08:'OBSERVE_TX',0x17:'FIFO_STATUS'}
def name(b):
    if b in CMD: return CMD[b]
    if b<0x20: return 'R_REGISTER '+REG.get(b,f'0x{b:02X}')
    if b<0x40: return 'W_REGISTER '+REG.get(b-0x20,f'0x{b-0x20:02X}')
    return f'0x{b:02X}'
def asc(v): return ''.join(chr(c) if 32<=c<127 else '' for c in v)
w=csv.writer(open(O+'LOG_SPI_NRF24L01_decodificado.csv','w',newline=''))
w.writerow(['tiempo_ms','comando','MOSI_hex','MISO_hex','STATUS','texto_ASCII'])
for x in tx:
    e=x['e'];mo=[int(''.join(str(z[0]) for z in e[k:k+8]),2) for k in range(0,len(e)-7,8)];mi=[int(''.join(str(z[1]) for z in e[k:k+8]),2) for k in range(0,len(e)-7,8)]
    if not mo: continue
    txt=asc(mo[1:]) if mo[0]==0xA0 else asc(mi[1:]) if mo[0]==0x61 else ''
    w.writerow([f"{x['t']*1e3:.3f}",name(mo[0]),' '.join(f'{v:02X}' for v in mo),' '.join(f'{v:02X}' for v in mi),f'0x{mi[0]:02X}',txt])
# I2C
rows=list(csv.reader(open(D+'LOG_I2C_OLED_crudo_SaleaeLogic.csv')))[1:]
t=[float(r[0]) for r in rows];sda=[int(r[1]) for r in rows];scl=[int(r[2]) for r in rows]
fr=[];cur=None;bits=[]
for i in range(1,len(t)):
    if scl[i]==1 and scl[i-1]==1 and sda[i-1]==1 and sda[i]==0:
        if cur: fr.append(cur)
        cur={'t':t[i],'b':[]};bits=[]
    elif scl[i]==1 and scl[i-1]==1 and sda[i-1]==0 and sda[i]==1:
        if cur: cur['end']=t[i];fr.append(cur);cur=None
    elif scl[i]==1 and scl[i-1]==0 and cur is not None:
        bits.append(sda[i])
        if len(bits)==9: cur['b'].append((int(''.join(map(str,bits[:8])),2),bits[8]==0));bits=[]
w=csv.writer(open(O+'LOG_I2C_OLED_decodificado.csv','w',newline=''))
w.writerow(['tiempo_ms','duracion_ms','direccion_7bit','tipo','n_bytes','bytes_hex(primeros 8)','ACK_todos'])
CM={0x21:'COLUMN_ADDR',0x22:'PAGE_ADDR'}
for f in fr:
    b=f['b']
    if len(b)<2: continue
    ad=b[0][0]>>1
    if ad!=0x3C: continue
    if b[1][0]==0x80: tipo='Comando '+(CM.get(b[2][0],f'0x{b[2][0]:02X}') if len(b)>2 else '')
    elif b[1][0]==0x40: tipo=f'Datos de pantalla ({len(b)-2} bytes)'
    else: tipo='otro'
    w.writerow([f"{f['t']*1e3:.3f}",f"{(f.get('end',f['t'])-f['t'])*1e3:.3f}",'0x3C',tipo,len(b),' '.join(f'{v:02X}' for v,_ in b[:8]),all(a for _,a in b)])
print('ok')
