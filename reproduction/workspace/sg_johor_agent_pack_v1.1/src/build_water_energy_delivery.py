"""D188 forward commissioning and load age, fixed native phases, conditional utility chains."""
from pathlib import Path
from collections import defaultdict
import csv,json,copy,math,hashlib,heapq,html,zipfile
import numpy as np
from scipy.optimize import linprog
from openpyxl import Workbook
from openpyxl.styles import Font,PatternFill,Alignment
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import build_water_energy_integrated as parent
R=Path(__file__).resolve().parents[1];D=R/'data/water_energy_delivery_v1';O=R/'outputs/water_energy_delivery_v1'
YEARS=range(2026,2031);REGIONS=parent.REGIONS;TYPES=parent.TYPES
FIELDS=['planned_end_IT_MW','commissioned_end_IT_MW','service_end_IT_MW','waiting_end_IT_MW','curtailed_end_IT_MW','planned_equivalent_IT_MW','commissioned_equivalent_IT_MW','service_equivalent_IT_MW','waiting_IT_MW_year','curtailed_IT_MW_year','IT_electricity_GWh','facility_electricity_GWh','direct_water_ML','annual_mean_water_MLD','end_rated_power_MW','end_average_power_MW','end_peak_water_MLD','reserved_peak_water_MLD']+[k+'_ML' for k in TYPES]
def read(p):return parent.read(p)
def sha(p):return parent.sha(p)
def dump(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n')
def write(name,rows):
 keys=list(dict.fromkeys(k for r in rows for k in r)) or ['status']
 with (D/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=keys);w.writeheader()
  for r in rows:w.writerow({k:json.dumps(v,ensure_ascii=False) if isinstance(v,(dict,list)) else v for k,v in r.items()})
def group(rows,keys):
 out={}
 for r in rows:
  k=tuple(r[x] for x in keys)
  if k not in out:out[k]={**dict(zip(keys,k)),**dict.fromkeys(FIELDS,0.),'leaf_rows':0}
  for f in FIELDS:out[k][f]+=r[f]
  out[k]['leaf_rows']+=1
 return list(out.values())
def scenarios(cfg,old):
 names=['reference','low','high','lf_low','lf_high','pue_low','pue_high','wue_low','wue_high','startup_pue','peak_low','peak_high','allocation_low','allocation_high','swro_feed','recovery_low','recovery_high','water_delay','power_delay','both_delay','early','drought20','drought40','ndp_nonoverlap','redundant_feeds','bw_option','low_water_tech','low_water_tech_high_penalty','rain_shortfall']
 rows=[]
 for s in old['scenarios']:
  if s['scenario'] in names:rows.append({**s,**cfg['parameters']})
 ref=rows[0]
 def add(name,label,family,**kw):rows.append({**ref,**kw,'scenario':name,'label':label,'family':family})
 add('generation_late','新增区域电源晚一年','区域发电交付',generation_shift=1.)
 add('generation_early','新增区域电源早半年','区域发电交付',generation_shift=-.5)
 add('tanjung_unavailable','Tanjung Sauh暂不向Batam供电','Tanjung Sauh分配',tanjung_batam_share=0.)
 add('tanjung_full','Tanjung Sauh全部向Batam供电','Tanjung Sauh分配',tanjung_batam_share=1.)
 add('growth_zero','Batam非DC峰值零增长','非DC竞争',batam_other_growth=0.)
 add('growth_high','Batam非DC峰值年增6%','非DC竞争',batam_other_growth=.06)
 add('reserve_zero','Batam不留规划备用','备用策略',batam_reserve=0.)
 add('reserve_high','Batam规划备用25%','备用策略',batam_reserve=.25)
 add('no_regional_gate','仅园区与合同约束','区域电力约束',regional_gate=False)
 add('johor_connection_gate','Johor全国连接份额迁移约束','Johor区域连接代理',johor_gate=True)
 add('reverse_priority','同一供给下反向准入顺序','准入顺序',admission_order='reverse')
 add('planned_age','同一新交付容量仍按原计划计龄','爬坡时钟',linked_age=False)
 add('forward_shared_only','仅原三个共享系统的前向准入','',regional_gate=False,extended_gates=False)
 add('ktp_low','KTP占组合25%','DayOne分配',ktp_share=.25)
 add('ktp_high','KTP占组合50%','DayOne分配',ktp_share=.5)
 add('swro_alternative','SWRO1200L/s未定位方案按原池比例迁移','SWRO方案解释',swro_scale=1200/750)
 return rows

def generation_assets():
 rows=[]
 def add(key,region,mw,cod,kind,status,source,included,reason):rows.append(dict(asset_id=key,region=region,nameplate_MW=mw,working_COD=cod,quantity_basis=kind,status=status,source_keys=source,included_in_reference_generation=included,nonduplication_rule=reason))
 add('SG_KSC','SG',600,2026+148/365,'CCGTgeneration','operational2026-05-29','delivery:SGKSC',False,'embedded EMA annual effective supply;neveraddedagain')
 add('SG_SEMBCORP','SG',600,2027.,'CCGTgeneration','Q42026target','delivery:SGSC',False,'embedded EMA total;full-year2027workingdate')
 add('SG_YTLSERAYA','SG',600,2028.,'CCGTgeneration','end2027awardtarget','delivery:SGYTL',False,'embedded EMA total;separateJohorYTL')
 add('SG_PACIFICLIGHT','SG',600,2029.,'CCGTgeneration','2029awardtarget','delivery:SGPL',False,'embedded EMA total')
 add('SG_IMPORT900','SG',900,2029.,'conditionaltrade','approvals_notfirm','delivery:SGIMPORT',False,'EMA excludesunfirmimports;notJohoradditionalDCelectricity')
 add('SG_TUAS2031','SG',670,2032.,'CCGTgeneration','end2031deliverytarget','delivery:SGRFP',False,'outside2030;embeddedfutureEMAforecasts')
 add('BAT_TANJUNG','BATAM',300,2027.,'firststagegeneration','construction;Dec2026supplytarget','delivery:BAT300',True,'only300total;secondunitunquantified;notaddold2x100MoU')
 add('BAT_SAGULUNG','BATAM',150,2028.5,'PLTMGgeneration','AMDALconsultancytender;CODassumed','delivery:BAT150',True,'identityseparatefrom2025rentalamendment;potential400/860planoverlapnotadded')
 add('BAT_KABIL_GEN','BATAM',150,2029.,'PLTGUgeneration','AMDALconsultancytender;CODassumed','delivery:BAT150',True,'separatefromDayOne450MWcustomercontract')
 add('BAT_MAXPOWER_RENT','BATAM',150,2025.,'rentalgeneration','2025amendment','delivery:BATRENT;delivery:METHOD',False,'assumedalreadyin880.8March2026availability;nogrossaddition')
 add('BAT_LEGACY400','BATAM',400,2029.,'programmetotal','targetonly;mappingunresolved','integrated:BAT_PLAN',False,'noaddwith150+150orTanjungwithoutscopebridge')
 add('BAT_LEGACY860','BATAM',860,2032.,'programmetotal','2032planning','integrated:BAT_PLAN',False,'contains400;outsidehorizon;noadditivebooking')
 return rows

class Model:
 def __init__(self,phases,old,cfg):
  self.p=phases;self.old=old;self.cfg=cfg;self.n=len(phases);self.assets={r['asset_id']:{**r,'quantity':float(r['quantity']),'reference_COD':float(r['reference_COD'])} for r in read(R/'data/water_energy_integrated_v1/shared_assets.csv')}
  self.ids=[p['project_id'] for p in phases];self.base=np.array([p['capacity_role']=='baseline' for p in phases]);self.reg=np.array([p['region'] for p in phases])
  self.base_ref_dc_bat=sum(p['native_IT_MW']*parent.coefficients(p,2026,old['scenarios'][0],old)[0]*parent.coefficients(p,2026,old['scenarios'][0],old)[1]*cfg['parameters']['dc_operating_peak'] for p in phases if p['region']=='BATAM' and p['capacity_role']=='baseline')
 def qty(self,k):return self.assets[k]['quantity']
 def active(self,k,t,s):
  a=self.assets[k];return t+1e-9>=a['reference_COD']+((s['water_shift'] if a['resource']=='water' else s['power_shift']) if a['reference_COD']>2026 else 0)
 def stable(self,s):
  out=[]
  for p in self.p:
   vals=[parent.coefficients(p,p['COD']+a,s,self.old) for a in [.5,1.5,10]]
   out.append(tuple(max(z[i] for z in vals) for i in range(3)))
  return np.array(out)
 def bat_capacity(self,t,s):
  supply=s['batam_base_available_MW']
  for key,cod,mw,share in [('BAT_TANJUNG',s['tanjung_COD'],300,s['tanjung_batam_share']),('BAT_SAGULUNG',s['sagulung_COD'],150,1),('BAT_KABIL_GEN',s['kabil_generation_COD'],150,1)]:
   if t+1e-9>=cod+s['generation_shift']:supply+=mw*share*s['batam_new_availability']
  other=(s['batam_base_peak_MW']-self.base_ref_dc_bat)*(1+s['batam_other_growth'])**max(0,t-2026)
  return max(0.,supply/(1+s['batam_reserve'])-other),supply,other
 def constraints(self,t,s,stable):
  lf,pu,wu=stable.T;power=pu;water=lf*wu*.024*s['water_peak'];rows=[]
  def add(key,res,members,cap,factor=1.,basis='',sid='',co=None,physical=None):
   mask=np.array([pid in members for pid in self.ids]);v=(power if res=='power' else water)*mask*factor if co is None else co
   rows.append(dict(constraint_id=key,resource=res,cap=cap,physical_cap=cap if physical is None else physical,co=v,basis=basis,system_id=sid))
  def grid(pid,sid):add('GRID_'+pid,'power',[pid],self.qty('GRID_'+pid) if self.active('GRID_'+pid,t,s) else self.qty('BASE_POWER_'+pid),basis='unverifiedfixedcampusadequacyproxy',sid=sid)
  if s['local_gates']:
   for sy in self.old['systems']:
    sid=sy['system_id'];ids=sy['project_ids']
    if sid=='KULAI_SEDENAK':
     cap=self.qty('KULAI_BASE')+(50*s['sem_share']*s['network_delivery']*(1-s['drought']) if self.active('SEM50',t,s) else 0.)
     add('SEM50_POOL','water',ids,cap,basis='50MLDtreatedregionalincrement*DCshare*delivery;existingfloorindependent',sid=sid)
     add('WEST31_ROUTE','water',['JHP045'],31*s['network_delivery']*(1-s['drought']) if self.active('WEST31',t,s) else 0,basis='serialroutewithinparent;31coverageproxy',sid=sid)
     add('WEST_POWER','power',['JHP045'],1890 if self.active('WEST_POWER',t,s) else 0,basis='deviceN-1envelope;notfirmgrid',sid=sid)
     add('YTL_POWER','power',['JHP009'],300+(1320 if self.active('YTL_POWER_UPGRADE',t,s) else 0),basis='historic300+1320analystupgrade',sid=sid)
     for pid in ids:
      if pid not in ['JHP009','JHP045']:grid(pid,sid)
    elif sid=='JOHOR_REUSE':
     der=1-s['reclaimed_derating'];rec=s['reuse_recovery']
     add('MY07_WATER','water',['JHP008'],4*rec*der,basis='feed4*recovery',sid=sid)
     add('COMP_WATER','water',['JHP034'],4*rec*der,basis='processing4conservativefeedinterpretation',sid=sid)
     add('IWK12_PARENT','water',['JHP008','JHP034'],12*rec*der,basis='parentfeednotadditional12net',sid=sid)
     add('AT_WPP','water',['JHP003','JHP004'],self.qty('AT_WPP')*der if self.active('AT_WPP',t,s) else self.qty('AT_TEMP'),basis='fixed1.47997sizinghypothesis;independentfeed',sid=sid)
     add('MY07_POWER','power',['JHP008'],400,basis='ESA notproved400energized',sid=sid)
     for pid in ['JHP034','JHP003','JHP004']:grid(pid,sid)
    else:
     ng=[p for p in ids if p not in ['BPP003','BPP006']];kb=['BPP003','BPP006']
     for k,temp,ids0 in [('NONGSA_SWRO','NONGSA_TEMP',ng),('KABIL_SWRO','KABIL_TEMP',kb)]:
      a=self.active(k,t,s);rec=s['swro_recovery'] if s['water_delivery_basis']=='feed' else 1;f=1. if s.get('rain_shortfall') else .95
      cap=self.qty(k)*s['swro_scale']*s['swro_share']*s['network_delivery']*rec*(1-s['swro_derating']) if a else self.qty(temp)
      if a:cap=max(self.qty(temp)*f,cap)
      add(k,'water',ids0,cap,f if a else 1,basis='geographicpool;productvsfeedscenario;rainfractionassumed',sid=sid)
     npower=self.qty('NDP_POWER') if self.active('NDP_POWER',t,s) else sum(self.qty('BASE_POWER_'+p) for p in ng)
     if s['ndp_nonoverlap'] and self.active('ALTIVA_POWER',t,s):npower+=self.qty('ALTIVA_POWER')
     add('NDP_POWER','power',ng,npower,basis='contractceilingnested;notgeneration',sid=sid)
     red=.5 if s['redundant_feeds'] else 1
     add('ALTIVA_POWER','power',['BPP008'],self.qty('ALTIVA_POWER')*red if self.active('ALTIVA_POWER',t,s) else 0,basis='690MVA*.95PFworking;parentoverlapunknown',sid=sid)
     add('BW_POWER','power',['BPP005'],self.qty('BW_POWER')*red+(self.qty('BW_OPTION') if s['bw_option'] and self.active('BW_OPTION',t,s) else 0),sid=sid)
     add('KABIL_POWER','power',['BPP006'],450 if self.active('KABIL_POWER',t,s) else 0,sid=sid,basis='511MVAreported450MWcontract')
     add('NEUTRA_POWER','power',['BPP003'],81 if self.active('NEUTRA_POWER',t,s) else 0,sid=sid,basis='90MVA*.9PFproxy')
   if s.get('extended_gates',True):
    add('DAYONE_KTP_WATER','water',['JHP006'],(s['ktp_future_MLD'] if t>=s['ktp_future_COD']+s['water_shift'] else s['ktp_current_MLD'])*(1-s['drought']),s['ktp_share'],basis='KTPscopeallocationnotwholeNTPorSemangar',sid='DAYONE_KTP')
    ms=t>=s['ms_COD']+s['water_shift'];add('MS_WATER','water',['BXT-JH-076'],1.06 if ms else 0,basis='quota;availabilitydateassumed',sid='STANDALONE')
    add('MS_POWER','power',['BXT-JH-076'],300 if t>=s['ms_COD']+s['power_shift'] else 0,basis='allocation;availabilitydateassumed',sid='STANDALONE')
    add('TM_POWER','power',['JHP015'],280 if t>=s['tm_COD']+s['power_shift'] else 0,basis='ESA;notactualenergization',sid='STANDALONE')
    add('EMP_POWER','power',['JHP027'],145 if t>=s['emp_COD']+s['power_shift'] else 0,basis='securedfirsttranche;dateproxy',sid='STANDALONE')
  if s['regional_gate']:
   current=self.bat_capacity(t,s)[0]
   future=[t,2031-1e-8]
   for cod in [s['tanjung_COD'],s['sagulung_COD'],s['kabil_generation_COD']]:
    v=cod+s['generation_shift']
    if t<v<2031:future.append(v-1e-7)
   floor=min(self.bat_capacity(z,s)[0] for z in future)
   mask=self.reg=='BATAM';co=mask*(lf*pu*s['dc_operating_peak']+lf*wu*.024*.95/s['network_delivery']*s['swro_specific_energy_kWh_m3']/24)
   add('BATAM_REGIONAL_POWER','power',[],floor,basis='available/(1+reserve)-nonDC;futureminimumreservation;SWROoffsitepowerseparate',sid='BATAM_REGIONAL',co=co,physical=current)
  if s['johor_gate']:
   budget=s['johor_fraction']*(4500+s['johor_national_increment_MW']*max(0,t-2026))
   add('JOHOR_CONNECTION_PROXY','power',[],budget,basis='national4.5GWconnected*securedJohor68%transfer+1GW/yr*share;notfirmlocalcapacity',sid='JOHOR_REGIONAL',co=power*(self.reg=='JOHOR'))
  return rows
 def run(self,s,detail=True):
  n=self.n;stable=self.stable(s);commissioned=np.where(self.base,[p['native_IT_MW'] for p in self.p],0.)
  cohorts=[dict(i=i,mw=float(commissioned[i]),born=2026.,baseline=True) for i in range(n) if commissioned[i]>0]
  birthrows=[];usage=[];steps=[];acc=defaultdict(lambda:dict.fromkeys(FIELDS,0.));ends={};factors=[]
  dates=set([2026.,2031.]+[2026+k/12 for k in range(61)])
  for p in self.p:
   for v in [p['COD'],p['COD']+1,p['COD']+2]:
    if 2026<v<2031:dates.add(v)
  for a in self.assets.values():
   v=a['reference_COD']+((s['water_shift'] if a['resource']=='water' else s['power_shift']) if a['reference_COD']>2026 else 0)
   if 2026<v<2031:dates.add(v)
  for v in [s['ktp_future_COD']+s['water_shift'],s['ms_COD']+s['power_shift'],s['ms_COD']+s['water_shift'],s['emp_COD']+s['power_shift'],s['tm_COD']+s['power_shift']]+[s[k]+s['generation_shift'] for k in ['tanjung_COD','sagulung_COD','kabil_generation_COD']]:
   if 2026<v<2031:dates.add(v)
  heap=sorted(dates);heapq.heapify(heap);a=heapq.heappop(heap);registered=set(dates)
  while heap:
   planned=np.array([parent.amount(p,a+1e-8) for p in self.p]);cs=self.constraints(a,s,stable)
   A=np.array([r['co'] for r in cs]);caps=np.array([r['cap'] for r in cs]);used=A@commissioned if len(cs) else np.array([])
   candidates=[i for i in range(n) if planned[i]-commissioned[i]>1e-7]
   candidates.sort(key=lambda i:(self.p[i]['COD'],self.p[i]['phase_id']),reverse=s['admission_order']=='reverse')
   for i in candidates:
    room=planned[i]-commissioned[i];co=A[:,i] if len(cs) else np.array([]);mask=co>1e-12
    if mask.any():room=min(room,max(0.,float(np.min((caps[mask]-used[mask])/co[mask]))))
    if room<=1e-7:continue
    commissioned[i]+=room;used+=co*room
    cohorts.append(dict(i=i,mw=float(room),born=a,baseline=False));birthrows.append(dict(scenario=s['scenario'],phase_id=self.p[i]['phase_id'],project_id=self.ids[i],region=self.p[i]['region'],planned_COD=self.p[i]['COD'],conditional_opening=a,commissioned_IT_MW=float(room),delay_years=max(0,a-self.p[i]['COD']),boundary='partialanalyticalcommissioning;notobservedRFS'))
    for v in [a+1,a+2]:
     if v<2031 and v not in registered:heapq.heappush(heap,v);registered.add(v)
   b=heapq.heappop(heap)
   if b-a<1e-10:a=b;continue
   t=(a+b)/2;dt=b-a;year=int(t);served=commissioned.copy()
   operating_caps=np.array([r['physical_cap'] for r in cs])
   if len(cs) and np.any(A@served>operating_caps+1e-6):
    z=linprog(-self.base.astype(float),A_ub=A,b_ub=operating_caps,bounds=list(zip(np.zeros(n),commissioned)),method='highs')
    if not z.success:raise ValueError(z.message)
    z2=linprog(-np.ones(n),A_ub=A,b_ub=operating_caps,A_eq=[self.base.astype(float)],b_eq=[float(self.base@z.x)],bounds=list(zip(np.zeros(n),commissioned)),method='highs')
    if not z2.success:raise ValueError(z2.message)
    served=np.maximum(0,z2.x)
   factor=np.divide(served,commissioned,out=np.ones(n),where=commissioned>0);factors.append(factor)
   energies=np.zeros(n);itenergy=np.zeros(n);waters=np.zeros(n);endpower=np.zeros(n);endavg=np.zeros(n);endwater=np.zeros(n);routed={k:np.zeros(n) for k in TYPES}
   for c in cohorts:
    i=c['i'];p=self.p[i];q={**p,'COD':c['born']} if s['linked_age'] else p
    lf,pu,wu=parent.coefficients(q,t,s,self.old);lfend,puend,wuend=parent.coefficients(q,b-1e-9,s,self.old);mw=c['mw']*factor[i]
    v=mw*lf*wu*8.76*dt;waters[i]+=v;itenergy[i]+=mw*lf*8.76*dt;energies[i]+=mw*lf*pu*8.76*dt
    endpower[i]+=c['mw']*puend;endavg[i]+=mw*lfend*puend;endwater[i]+=mw*lfend*wuend*.024*s['water_peak']
    for typ,share in parent.water_mix(p,t,s).items():routed[typ][i]+=v*share
   for i,p in enumerate(self.p):
    row=acc[(i,year)];row['planned_equivalent_IT_MW']+=planned[i]*dt;row['commissioned_equivalent_IT_MW']+=commissioned[i]*dt;row['service_equivalent_IT_MW']+=served[i]*dt
    row['waiting_IT_MW_year']+=(planned[i]-commissioned[i])*dt;row['curtailed_IT_MW_year']+=(commissioned[i]-served[i])*dt
    row['IT_electricity_GWh']+=itenergy[i];row['facility_electricity_GWh']+=energies[i];row['direct_water_ML']+=waters[i]
    for k in TYPES:row[k+'_ML']+=routed[k][i]
    ends[(i,year)]=dict(planned_end_IT_MW=float(planned[i]),commissioned_end_IT_MW=float(commissioned[i]),service_end_IT_MW=float(served[i]),waiting_end_IT_MW=float(max(0,planned[i]-commissioned[i])),curtailed_end_IT_MW=float(max(0,commissioned[i]-served[i])),end_rated_power_MW=float(endpower[i]),end_average_power_MW=float(endavg[i]),end_peak_water_MLD=float(endwater[i]),reserved_peak_water_MLD=float(commissioned[i]*stable[i,0]*stable[i,2]*.024*s['water_peak']))
   for c in cs:
    if detail:usage.append(dict(scenario=s['scenario'],year=year,interval_start=a,interval_end=b,constraint_id=c['constraint_id'],system_id=c['system_id'],resource=c['resource'],available=c['cap'],physical_available=c['physical_cap'],reserved_commissioned=float(c['co']@commissioned),reserved_service=float(c['co']@served),requested_stable_requirement=float(c['co']@planned),operating_service_factor_min=float(min(factor[c['co']>0],default=1)),capacity_shortfall=max(0,float(c['co']@planned)-c['cap']),unit='MW' if c['resource']=='power' else 'MLD',source_boundary=c['basis'],coefficients={self.p[i]['phase_id']:float(v) for i,v in enumerate(c['co']) if v}))
   if detail:
    for reg in REGIONS:
     ix=self.reg==reg;steps.append(dict(scenario=s['scenario'],region=reg,interval_start=a,interval_end=b,planned_IT_MW=float(planned[ix].sum()),commissioned_IT_MW=float(commissioned[ix].sum()),service_IT_MW=float(served[ix].sum()),waiting_IT_MW=float((planned-commissioned)[ix].sum()),curtailed_IT_MW=float((commissioned-served)[ix].sum())))
   a=b
  annual=[]
  for i,p in enumerate(self.p):
   for y in YEARS:
    row={**acc[(i,y)],**ends[(i,y)]};row['annual_mean_water_MLD']=row['direct_water_ML']/365
    annual.append(dict(scenario=s['scenario'],year=y,region=p['region'],project_id=p['project_id'],phase_id=p['phase_id'],shared_system=p['shared_system'],**row,load_age_boundary='conditionalcommissioningcohorts' if s['linked_age'] else 'nativeplannedagecounterfactual',adequacy_boundary='localgateorBatamregional' if p['shared_system'] or p['region']=='BATAM' or p['project_id'] in ['JHP006','BXT-JH-076','JHP015','JHP027'] else 'unquantifiedlocaldeliveryadequacyproxy',source_keys=';'.join(p['sources']+['delivery:METHOD'])))
  return annual,birthrows,usage,steps

def net_delivery(model,cfg):
 rows=[]
 defs=[('SEM50',50,'MLDtreated','regional',.3,.6,.9,.8,.9,.95,'SEM50_POOL','regional:SEM2027;delivery:SEMPIPE','publictreatedquantity;DCshare/deliveryassumed'),('WEST31',31,'MLDpotableoffer','park',1,1,1,.8,.9,.95,'WEST31_ROUTE','regional:STEP','serialwithinSemangar;31MLDcoverageunknown'),('MY07_WATER',4,'MLDfeed','project',1,1,1,.8,.9,.95,'IWK12_PARENT','resource:C06BS15;macro:BDC90','feedinput;recoverynotmeter'),('COMP_WATER',4,'MLDprocessing','project',1,1,1,.8,.9,.95,'IWK12_PARENT','regional:COMP','processingmayalreadybeproduct;referenceconservativefeed'),('IWK12',12,'MLDfeed','parent',1,1,1,.8,.9,.95,'','resource:C06BS15','feedincludes4+4;remaining4unassigned'),('AT_WPP',model.qty('AT_WPP'),'MLDnetproxy','project',1,1,1,1,1,1,'','regional:IFC52336;delivery:METHOD','fixedsizinghypothesisnotdisclosedplantcapacity'),('NONGSA_SWRO',34.56,'MLDtreatmentmodule','geographic',.5,.75,.9,.8,.9,.95,'','macro:BATAMGOV;delivery:SWRO2026','400L/sproductworking;feedalternative*.45;not1000intake'),('KABIL_SWRO',30.24,'MLDplannedmodule','geographic',.5,.75,.9,.8,.9,.95,'','macro:BATAMGOV;delivery:SWRO2026','350L/sproductworking;DayOnedemand350differentobservation')]
 for key,gross,unit,scope,sl,sr,sh,dl,dr,dh,parentid,source,bound in defs:
  a=model.assets[key];rows.append(dict(asset_id=key,resource='water',gross_quantity=gross,gross_unit=unit,scope=scope,allocation_low=sl,allocation_reference=sr,allocation_high=sh,delivery_or_recovery_low=dl,delivery_or_recovery_reference=dr,delivery_or_recovery_high=dh,net_low_MLD=gross*sl*dl,net_reference_MLD=gross*sr*dr,net_high_MLD=gross*sh*dh,working_COD=a['reference_COD'],COD_low=max(2026,a['reference_COD']-1),COD_high=a['reference_COD']+1,parent_or_serial_constraint=parentid,source_keys=source,applicability=bound))
 for k,gross,net,source,cod in [('DAYONE_KTP',10,9,'macro:BMG10;macro:KTPHAND;macro:KTPRUN',2026),('DAYONE_KTP_FUTURE',23,20.7,'macro:BMG10;delivery:METHOD',2028),('MS_QUOTA',1.06,1.06,'followup:WF-MSFSPA;delivery:METHOD',2028)]:rows.append(dict(asset_id=k,resource='water',gross_quantity=gross,gross_unit='MLD',net_low_MLD=net*.8,net_reference_MLD=net,net_high_MLD=net,working_COD=cod,COD_low=max(2026,cod-1),COD_high=cod+1,source_keys=source,applicability='utility/plantquantitywithscope/date/netinterpretationproxies'))
 for a in model.assets.values():
  if a['resource']=='power' and not a['asset_id'].startswith('BASE_POWER'):rows.append(dict(asset_id=a['asset_id'],resource='power',gross_quantity=a['quantity'],gross_unit='MWworking',working_COD=a['reference_COD'],COD_low=max(2026,a['reference_COD']-1),COD_high=a['reference_COD']+1,source_keys=a['source_keys'],applicability=a['evidence_class']))
 return rows

def regional_power(model,ss):
 rows=[];supply=[11800,13000,13700,14400,14500];base=[8500,8700,8900,9200,9400];high=[8900,9300,9700,10300,10800];e=[61600,63200,64800,66500,67600];eh=[65400,68800,72100,76300,80400]
 for s in ss:
  for j,y in enumerate(YEARS):
   rows.append(dict(scenario=s['scenario'],region='SG',year=y,end_available_or_budget_MW=supply[j],peak_base_MW=base[j],peak_high_MW=high[j],generation_base_GWh=e[j],generation_high_GWh=eh[j],reserve_rule=.27,base_margin_MW=supply[j]-base[j]*1.27,upper_margin_MW=supply[j]-high[j]*1.27,budget_kind='officialeffectiveplanningtotal;notDCallocation',hard_gate=False,source_keys='delivery:SGRFP',boundary='latestrevisedredlinecells;plantsalreadyembedded;forecastincludesDC;cannotaddinventoryloadagain'))
   frac=s['johor_fraction'];connected=4500+1000*max(0,y+1-2026);rows.append(dict(scenario=s['scenario'],region='JOHOR',year=y,end_available_or_budget_MW=connected*frac,connected_national_base_MW=4500,national_increment_MW_per_year=1000,johor_secured_share=frac,secured_national_MW=8300,secured_Johor_MW=8300*frac,actual_national_point_load_MW=850,actual_load_date='December2025',budget_kind='nationalconnectiontrajectorytransferproxy',hard_gate=s['johor_gate'],source_keys='delivery:TNB25;delivery:TNB26;delivery:METHOD',boundary='1GW/yearnationaltarget;68%securedsharetransferredtocompleted/future;notJohorfirmgeneration/headroom;850MWnotannualLF'))
   cap,p,other=model.bat_capacity(y+1-1e-8,s);cs=model.constraints(y+1-1e-8,s,model.stable(s));c=next((x for x in cs if x['constraint_id']=='BATAM_REGIONAL_POWER'),None)
   rows.append(dict(scenario=s['scenario'],region='BATAM',year=y,end_available_or_budget_MW=p,nonDC_peak_proxy_MW=other,base_system_peak_MW=761,base_available_MW=880.8,baseline_DC_peak_proxy_MW=model.base_ref_dc_bat,planning_reserve=s['batam_reserve'],DC_peak_budget_MW=cap,DC_commitment_budget_MW=c['cap'] if c else '',budget_kind='conditionalavailablegenerationminusnonDCandreserve',hard_gate=s['regional_gate'],source_keys='integrated:BAT_POWER;delivery:BAT300;delivery:BAT150;delivery:METHOD',boundary='futurepowerprojectsconditional;not450MWDayOnecontractnorNDPdeviceMW;880.8alreadyavailable'))
 return rows

def main():
 D.mkdir(exist_ok=True);O.mkdir(parents=True,exist_ok=True)
 cfg=json.load(open(D/'decisions.json'));old=json.load(open(R/'data/water_energy_integrated_v1/decisions.json'));native=read(R/'data/water_energy_base_v1/phase_base.csv')
 phases,projectparams,adoption,ramps=parent.make_parameters(native,old)
 for r in ramps:r['boundary']='D188baseline24+bin;eachconditionalcommissioningbatchownclock;planned_agecounterfactualseparate;notbilledoccupancy'
 model=Model(phases,old,cfg);ss=scenarios(cfg,old)
 annual=[];births=[];usage=[];steps=[];planned=[]
 for s in ss:
  ar,br,ur,st=model.run(s);annual+=ar;births+=br;usage+=ur;steps+=st
  _,rr,_=parent.annual_account(phases,old,s);planned+=rr
  print(s['scenario'],'complete',flush=True)
 reg=group(annual,['scenario','region','year']);projects=group(annual,['scenario','region','project_id','year']);sysannual=group([r for r in annual if r['shared_system']],['scenario','shared_system','year'])
 planmap={(r['scenario'],r['region'],r['year']):r for r in planned}
 delta=[]
 for r in reg:
  q=planmap[(r['scenario'],r['region'],r['year'])];delta.append(dict(scenario=r['scenario'],region=r['region'],year=r['year'],planned_facility_GWh=q['facility_electricity_GWh'],conditional_facility_GWh=r['facility_electricity_GWh'],postponed_or_curtailed_energy_GWh=q['facility_electricity_GWh']-r['facility_electricity_GWh'],planned_water_MLD=q['annual_mean_water_MLD'],conditional_water_MLD=r['annual_mean_water_MLD'],water_difference_MLD=q['annual_mean_water_MLD']-r['annual_mean_water_MLD'],boundary='servicepostponement/ageeffectnotenergyefficiencybenefit'))
 metrics=[]
 for s in ss:
  ar=[r for r in reg if r['scenario']==s['scenario']];end=[r for r in ar if r['year']==2030];period=[r for r in ar if r['year']>=2027]
  metrics.append(dict(scenario=s['scenario'],label=s['label'],family=s['family'],waiting2027_2030_MW_year=sum(r['waiting_IT_MW_year'] for r in period),curtailment2027_2030_MW_year=sum(r['curtailed_IT_MW_year'] for r in period),waiting2030_IT_MW=sum(r['waiting_end_IT_MW'] for r in end),commissioned2030_IT_MW=sum(r['commissioned_end_IT_MW'] for r in end),facility2030_TWh=sum(r['facility_electricity_GWh'] for r in end)/1000,water2030_MLD=sum(r['annual_mean_water_MLD'] for r in end)))
 ranks=[]
 for metric in ['waiting2027_2030_MW_year','facility2030_TWh','water2030_MLD']:
  families=defaultdict(list)
  for m in metrics:
   if m['family']:families[m['family']].append(m)
  rank=[]
  for f,rows in families.items():
   vals=rows+[metrics[0]];lo=min(vals,key=lambda x:x[metric]);hi=max(vals,key=lambda x:x[metric]);rank.append(dict(metric=metric,family=f,low=lo[metric],high=hi[metric],span=hi[metric]-lo[metric],low_case=lo['scenario'],high_case=hi['scenario'],range_type='deterministicrange_notprobability_orcausalimportance'))
  for i,r in enumerate(sorted(rank,key=lambda x:-x['span'])):r['rank']=i+1;ranks.append(r)
 openings=[];byp=defaultdict(list)
 for b in births:
  if b['scenario']=='reference':byp[b['phase_id']].append(b)
 for p in phases:
  br=byp[p['phase_id']];rr=next(r for r in annual if r['scenario']=='reference' and r['year']==2030 and r['phase_id']==p['phase_id']);mx=sum(b['commissioned_IT_MW'] for b in br)
  openings.append(dict(phase_id=p['phase_id'],project_id=p['project_id'],project_name=p['project_name'],region=p['region'],capacity_role=p['capacity_role'],native_IT_MW=p['native_IT_MW'],reference_fraction=p['native_reference_fraction'],native_planned_COD=p['COD'] if p['COD']!=9999 else '',conditional_first_opening='' if p['capacity_role']=='baseline' else min((b['conditional_opening'] for b in br),default=''),conditional_last_opening='' if p['capacity_role']=='baseline' else max((b['conditional_opening'] for b in br),default=''),baseline_equivalence_year=2026 if p['capacity_role']=='baseline' else '',opening_disposition='existingcutoffstock;historicalRFSunknown' if p['capacity_role']=='baseline' else 'conditionallyadmitted' if br else 'noadmissionby2030',weighted_delay_years=sum(b['commissioned_IT_MW']*b['delay_years'] for b in br)/mx if mx else '',reference2030_commissioned_IT_MW=rr['commissioned_end_IT_MW'],reference2030_waiting_IT_MW=rr['waiting_end_IT_MW'],boundary='conditionalpartialopeningproxy;baseline2026equivalencenotRFS;blanknotzeroMWfact'))
 gaps=read(R/'data/water_energy_integrated_v1/gap_disposition.csv')
 reviews={r['project_id']:r for r in cfg['project_reviews']}
 for r in gaps:r['D188_disposition']='已纳入全229分期交付与开业代理；原事实状态保留';r['D188_policy']='允许有来源边界的宏观近似，未确证项不冒称实证解决'
 power=regional_power(model,ss)
 tab=dict(readme=[dict(topic='范围',description='229原叶/125范围；2026–2030；45情景；2026存量全年等效非实际全年'),dict(topic='读法',description='计划需求、条件投运、供给受限服务和延期分别读；代理不等于实证交付'),dict(topic='准入',description='默认按原计划时间/phaseID顺序部分投运；稳定期需求预留；投运后独立计龄；Batam区域电源参考设闸，Johor另做代理情景'),dict(topic='Excel',description='年度分期/约束诊断Excel仅参考与低高情景；全部情景CSV与数据包齐备'),dict(topic='证据',description='17新来源/方法条目+旧606来源；15重点范围；保留417原补查记录')],
  phase_parameters=[{**{k:(';'.join(v) if k=='sources' else v) for k,v in p.items()},'LF_age_boundary':'conditionalopeningforD188;planned_agecounterfactualseparate','COD_unknown_sentinel_boundary':'9999internalonlyfornativeundated;baselineusescutoffstocknotopeningyear'} for p in phases],project_parameters=projectparams,parameter_adoption=adoption,ramps=ramps,annual_phase=annual,annual_region=reg,annual_project=projects,shared_annual=sysannual,phase_openings=openings,commissioning_cohorts=births,constraint_usage=usage,regional_intervals=steps,net_delivery=net_delivery(model,cfg),generation_assets=generation_assets(),regional_power=power,planned_region=planned,plan_delivery_delta=delta,scenario_metrics=metrics,sensitivity_ranking=ranks,project_reviews=cfg['project_reviews'],gap_disposition=gaps,scenario_parameters=ss,sources=cfg['sources'])
 # Cross-context screening: do not add inventory demand to EMA forecast already including DC.
 screens=[]
 for r in reg:
  p=next(x for x in power if (x['scenario'],x['region'],x['year'])==(r['scenario'],r['region'],r['year']))
  screens.append(dict(scenario=r['scenario'],region=r['region'],year=r['year'],DC_facility_TWh=r['facility_electricity_GWh']/1000,DC_end_average_power_MW=r['end_average_power_MW'],DC_end_rated_MW=r['end_rated_power_MW'],regional_budget_MW=p['end_available_or_budget_MW'],DC_share_generation_base=(r['facility_electricity_GWh']/p['generation_base_GWh'] if r['region']=='SG' else ''),Johor_rated_vs_connection_proxy_MW=(r['end_rated_power_MW']-p['end_available_or_budget_MW'] if r['region']=='JOHOR' else ''),boundary=p['boundary']))
 tab['regional_screen']=screens
 focus=[];stable=model.stable(ss[0]);refcs=model.constraints(2031-1e-8,ss[0],stable)
 for review in cfg['project_reviews']:
  pid=review['project_id'];ix=[i for i,p in enumerate(phases) if p['project_id']==pid];request=sum(parent.amount(phases[i],2031-1e-8)*stable[i,0]*stable[i,2]*.024*ss[0]['water_peak'] for i in ix)
  r=next(r for r in projects if r['scenario']=='reference' and r['project_id']==pid and r['year']==2030)
  cs=[c for c in refcs if any(c['co'][i]>0 for i in ix)];focus.append(dict(project_id=pid,project_name=next(p['project_name'] for p in phases if p['project_id']==pid),region=r['region'],planned2030_IT_MW=r['planned_end_IT_MW'],commissioned2030_IT_MW=r['commissioned_end_IT_MW'],waiting2030_IT_MW=r['waiting_end_IT_MW'],requested_stable_water_peak_MLD=request,commissioned_reserved_water_peak_MLD=r['reserved_peak_water_MLD'],actual_ramp_end_water_peak_MLD=r['end_peak_water_MLD'],actual_ramp_annual_water_MLD=r['annual_mean_water_MLD'],conditional_rated_grid_MW=r['end_rated_power_MW'],constraint_ids=';'.join(c['constraint_id'] for c in cs),constraint_net_ceilings={c['constraint_id']:c['physical_cap'] for c in cs},boundary='stablewatervsactualrampseparate;sharedceilingsnotexclusivetoproject;DayOneKTPonly40%watergate',source_keys=review['source_keys']))
 tab['project_delivery_thresholds']=focus
 bridge=[];oldsys=[r for r in read(R/'data/water_energy_integrated_v1/system_annual.csv') if r['scenario']=='reference']
 bridge.append(dict(stage='D187_interval_LP',waiting2027_2030_MW_year=sum(float(r['annual_service_deficit_MW_year']) for r in oldsys if int(r['year'])>=2027),waiting2030_IT_MW=sum(float(r['end_year_deferred_IT_MW']) for r in oldsys if r['year']=='2030'),scope='threeoriginalsystems21projects66leaves',interpretation='intervalserviceupperbound;notimmutablecommissionedstock'))
 for name in ['forward_shared_only','no_regional_gate','reference','planned_age']:
  m=next(r for r in metrics if r['scenario']==name);bridge.append(dict(stage=name,waiting2027_2030_MW_year=m['waiting2027_2030_MW_year'],waiting2030_IT_MW=m['waiting2030_IT_MW'],facility2030_TWh=m['facility2030_TWh'],water2030_MLD=m['water2030_MLD'],scope='all229leaveswithselectedgates',interpretation='successiveanalyticalrules;notallchangesattributabletonewevidence'))
 tab['model_bridge']=bridge
 for name,rows in tab.items():write(name,rows)
 dump(D/'scenario_metrics.json',metrics)
 publish(tab,cfg,model)
 inputs=[R/'data/water_energy_base_v1/phase_base.csv',R/'data/water_energy_integrated_v1/decisions.json',R/'data/water_energy_integrated_v1/shared_assets.csv',D/'decisions.json',R/'WATER_ENERGY_RESEARCH_POLICY.md',R/'src/assemble_water_energy_delivery.py',R/'src/build_water_energy_delivery.py',R/'src/check_water_energy_delivery.py']
 files=list(D.glob('*.csv'))+[D/'scenario_metrics.json',D/'figure_checks.json']+list(O.glob('*'))
 dump(D/'manifest.json',dict(decision_id='D188',status='BUILT_PENDING_VALIDATION',as_of='2026-10-08',counts={k:len(v) for k,v in tab.items()},inputs=[dict(path=str(p.relative_to(R)),sha256=sha(p)) for p in inputs if p.exists()],raw_captures=[dict(path=str(p.relative_to(R)),sha256=sha(p)) for p in (D/'raw').glob('*.json')],outputs=[dict(path=str(p.relative_to(R)),sha256=sha(p)) for p in files if p.is_file() and p.name!='DATA_AND_OUTPUTS.zip'],primary_keys=dict(phase_parameters=['phase_id'],phase_openings=['phase_id'],annual_phase=['scenario','phase_id','year'],annual_region=['scenario','region','year'],annual_project=['scenario','project_id','year'],shared_annual=['scenario','shared_system','year'],constraint_usage=['scenario','constraint_id','interval_start']),denominators='229disjointleafrows125projectscopes;2026cutoffbaselineequivalent;365days8760hours;0-12/12-24/24+monthsfromconditionalopening',exclusions='noinventoryrevision;unfirm900MWimportsnotadded;legacy400/860plansnotadditive;noextraSecondTanjungunitMW;noDCallocationofallnationalgeneration',time_order='decimalyearcontinuous;monthlyplusCOD/asset/ageevents',filters='referencefractionsfromnative;all229phasesall45cases;Exceldiagnosticsselectedcases',preservation=cfg['preservation']))
 print('BUILT',len(ss),'scenarios',len(births),'commissioningcohorts',len(usage),'constraintintervals',flush=True)

SHEETS=[('00_说明','readme'),('01_三地年度交付总账','annual_region'),('02_计划年度需求','planned_region'),('03_年度需求差异','plan_delivery_delta'),('04_全部229分期开业代理','phase_openings'),('05_补查队列','gap_disposition'),('06_分期年度低参考高','annual_phase'),('07_项目年度参考','annual_project'),('08_三个共享系统年度','shared_annual'),('09_逐批条件投运','commissioning_cohorts'),('10_净供水与送电链','net_delivery'),('11_区域电源项目','generation_assets'),('12_区域电力年度表','regional_power'),('13_区域电力筛查','regional_screen'),('14_重点项目交付边界','project_reviews'),('15_条件约束用量参考','constraint_usage'),('16_区域逐期参考','regional_intervals'),('17_交付情景影响','scenario_metrics'),('18_敏感性排序','sensitivity_ranking'),('19_情景参数','scenario_parameters'),('20_125项目参数','project_parameters'),('21_229分期参数','phase_parameters'),('22_参数采用','parameter_adoption'),('23_负载年龄档','ramps'),('24_来源登记','sources'),('25_重点项目交付阈值','project_delivery_thresholds'),('26_新旧模型分解','model_bridge')]
def publish(tab,cfg,model):
 wb=Workbook();wb.remove(wb.active)
 for title,name in SHEETS:
  rows=tab[name]
  if name=='annual_phase':rows=[r for r in rows if r['scenario'] in ['reference','low','high']]
  if name in ['annual_project','constraint_usage','regional_intervals']:rows=[r for r in rows if r['scenario']=='reference']
  ws=wb.create_sheet(title);keys=list(dict.fromkeys(k for r in rows for k in r)) or ['status'];ws.append(keys)
  for r in rows:ws.append([json.dumps(r.get(k,''),ensure_ascii=False) if isinstance(r.get(k,''),(dict,list)) else r.get(k,'') for k in keys])
  ws.freeze_panes='C2';ws.auto_filter.ref=ws.dimensions
  for c in ws[1]:c.font=Font(bold=True,color='FFFFFF');c.fill=PatternFill('solid',fgColor='334B59')
  for col in ws.columns:
   c=col[0];ws.column_dimensions[c.column_letter].width=min(48,max(16,len(str(c.value))+3))
  for row in ws.iter_rows(min_row=2):
   for c in row:
    if isinstance(c.value,float):c.number_format='0.000'
 wb.save(O/'SG_JOHOR_BATAM_WATER_ENERGY_DELIVERY.xlsx')
 plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False,'figure.facecolor':'white','axes.facecolor':'white','savefig.facecolor':'white'})
 ref=[r for r in tab['annual_region'] if r['scenario']=='reference'];fig,axes=plt.subplots(1,3,figsize=(12.5,3.9))
 figdata=[]
 for ax,region in zip(axes,REGIONS):
  rows=[r for r in ref if r['region']==region];x=[r['year'] for r in rows]
  ax.plot(x,[r['planned_end_IT_MW'] for r in rows],color='#747B80',marker='o',label='Planned IT')
  ax.plot(x,[r['commissioned_end_IT_MW'] for r in rows],color='#427F85',marker='o',label='Conditional commissioned IT')
  ax.fill_between(x,[r['commissioned_end_IT_MW'] for r in rows],[r['planned_end_IT_MW'] for r in rows],color='#D8DFDF',label='Waiting IT')
  ax.set_title(region);ax.set_xticks(x);ax.tick_params(axis='x',labelsize=8);ax.set_ylabel('IT capacity (MW)');ax.grid(axis='y',alpha=.15)
  figdata.extend(dict(panel=region,**{k:r[k] for k in ['year','planned_end_IT_MW','commissioned_end_IT_MW','waiting_end_IT_MW']}) for r in rows)
 axes[0].legend(frameon=False,fontsize=8);fig.suptitle('Conditional delivery: fixed planned capacity, resource-constrained openings',fontsize=12);fig.tight_layout();fig.savefig(O/'DELIVERY_ANNUAL.pdf');fig.savefig(O/'DELIVERY_ANNUAL.png',dpi=300);plt.close(fig);write('figure_delivery',figdata)
 ranks=[r for r in tab['sensitivity_ranking'] if r['metric']=='waiting2027_2030_MW_year'][:10];fig,ax=plt.subplots(figsize=(8.8,5.2))
 english={'WUE':'Water intensity (WUE)','LF':'Electrical load factor','干旱与可用率':'Drought / utility availability','Johor区域连接代理':'Johor connection budget proxy','区域电力约束':'Regional generation constraint','共享分配':'Shared supply allocation','协同交付':'Coordinated utility delivery','季节峰值':'Water peak factor','联动低水技术':'Low-water cooling / higher PUE','供水延期':'Water delivery delay','送电延期':'Power delivery delay','PUE':'Power usage effectiveness','备用策略':'Planning reserve','非DC竞争':'Other electricity demand growth','区域发电交付':'Generation delivery dates','SWRO流量口径':'SWRO product / feed basis','准入顺序':'Commissioning priority','Tanjung Sauh分配':'Tanjung Sauh grid allocation','SWRO方案解释':'Alternative SWRO scheme'}
 labels={r['family']:english.get(r['family'],r['low_case']+' / '+r['high_case']) for r in ranks};ax.barh(range(len(ranks)),[r['span'] for r in ranks],color='#648E96');ax.set_yticks(range(len(ranks)),[labels[r['family']] for r in ranks]);ax.invert_yaxis();ax.set_xlabel('2027–2030 waiting range (MW-years)');ax.set_title('Sensitivity of conditional commissioning');ax.grid(axis='x',alpha=.15);fig.tight_layout();fig.savefig(O/'DELIVERY_SENSITIVITY.pdf');fig.savefig(O/'DELIVERY_SENSITIVITY.png',dpi=300);plt.close(fig);write('figure_sensitivity',ranks)
 dump(D/'figure_checks.json',dict(region_panels=len(REGIONS),annual_rows=len(figdata),nonnegative_waiting=all(r['waiting_end_IT_MW']>=-1e-8 for r in figdata),sensitivity_rows=len(ranks),interval_type='scenarioenvelope_notconfidenceinterval'))
 (O/'FIGURE_NOTES.md').write_text('Annual figure: reference native IT availability versus conditional commissioned capacity, all229 disjoint leaves. Baseline2026 is cutoff-equivalent. Conditional generation dates and net allocations are assumptions.\n\nSensitivity figure: top10 deterministic one-family scenario spans of waiting2027–2030 MW-years. Project sequencing, technology and generation cases are distinct; no probabilities. CSV panels and JSON checks accompany PDF and300dpiPNG.\n')
 m=tab['scenario_metrics'][0];rp=[r for r in tab['regional_power'] if r['scenario']=='reference' and r['year']==2030];bm=next(r for r in rp if r['region']=='BATAM');notes=[]
 notes.append('# 水电交付与负载联动：2026–2030\n\n本版覆盖125项目范围、229原叶分期，原IT/Phase与实现率保持。45交付与参数情景。所有“投运”均为资源约束下的条件开业代理，不是已确认客户开业；2026存量为截止日全年等效，非CY2026实测。\n')
 notes.append('|2030参考|计划IT MW|条件投运IT MW|等待IT MW|设施用电 TWh/年|直接用水 MLD年均|\n|---|---:|---:|---:|---:|---:|')
 for r in ref:
  if r['year']==2030:notes.append(f"|{r['region']}|{r['planned_end_IT_MW']:.0f}|{r['commissioned_end_IT_MW']:.0f}|{r['waiting_end_IT_MW']:.0f}|{r['facility_electricity_GWh']/1000:.2f}|{r['annual_mean_water_MLD']:.1f}|")
 notes.append(f"\n2027–2030累计等待{m['waiting2027_2030_MW_year']:.0f}MW年。已投运但受约束的服务削减另列（参考累计{m['curtailment2027_2030_MW_year']:.2f}MW年）。少用水电是交付后移与负载年龄变化，不计作效率收益。")
 notes.append('\n净供水链：Semangar50MLD区域增量，参考DC份额60%及交付90%后为27MLD，加独立存量充分供给代理10.186MLD；West31MLD按27.9MLD下游串联，不能相加。MY07/Computility各4MLD接口按90%净产率为3.6MLD，IWK12MLD为进料父链。AirTrunk1.480MLD仅沿用固定工作尺度，实际WPP规模未知。')
 notes.append('\nNongsa400L/s与Kabil350L/s分别规划34.56/30.24MLD，参考DC75%和管网90%后为23.328/20.412MLD。未确认为已落实净产水；800+400L/s另一方案未定位，单列情景，不与750L/s相加。5%雨水只是敏感性假设。')
 notes.append(f"\nBatam区域电力参考2030可用量{bm['end_available_or_budget_MW']:.1f}MW，包含880.8MW已披露可用基线、Tanjung Sauh300MW首期按75%归Batam及90%可用率，以及Sagulung/Kabil各150MW按90%可用率。后两项只有环评咨询招标，2028.5/2029COD是工作假设。15%备用与非DC年增3%后DC峰值预算为{bm['DC_peak_budget_MW']:.1f}MW。450MW DayOne合同、NDP/Altiva设备合同不是新增发电；400/860MW旧规划不再叠加。")
 notes.append('\nSG采用EMA2026年9月RFP修订后有效供给11.8/13.0/13.7/14.4/14.5GW；2030上端峰值10.8GW，27%备用后约784MW余量。EMA预测已含DC，未把本库存再次加到官方峰值。Johor无直接全州年度可交付电力，采用全国4.5GW已连接、68%已签容量份额及1GW/年目标做条件迁移筛查；主参考不把这项代理硬当地方电网容量，另做限制情景。')
 notes.append('\n负载时钟：按原计划顺序部分准入，为稳定期水峰值、额定合同电力和Batam运行峰值预留供给；一旦准入不撤销投运容量。每一批准入从自己的条件开业日起计算0–12/12–24/24+月LF。不可行的既有基线保留原容量，服务削减另列。反向准入与旧计划计龄分别对照，客户真实优先级仍未知。')
 notes.append('\n敏感性按等待MW年、设施TWh、直接水MLD分别排序；供电、供水和低水高PUE交换在同一约束链中。参考前三项等待敏感性：'+ '、'.join(r['family'] for r in ranks[:3])+'。情景跨度不代表发生概率或因果重要性。')
 notes.append('\n剩余实证缺口：NTP净水配额与电力MW；Semangar分配/23km管网完工；YTL真实升级MW与COD；MY07/Computility净产水计量；AirTrunkWPP规模；Batam海淡产品/进料、取排水/管道、工程COD；Tanjung Sauh归Batam份额和新增燃气工程/气源；NDP/Altiva合同重叠。其余未量化项目仍使用交付充分代理；417原事实补查记录完整保留。宏观首版可以使用，不能解读为全面实物交付核验。')
 notes.append('\n[Excel](SG_JOHOR_BATAM_WATER_ENERGY_DELIVERY.xlsx) · [方法](REVIEW.md) · [数据包](DATA_AND_OUTPUTS.zip)。数值来自annual_region、net_delivery、regional_power、scenario_metrics和sensitivity_ranking。')
 (O/'CONCLUSIONS.md').write_text('\n'.join(notes)+'\n')
 method='''# D188 方法与证据边界

遵循WATER_ENERGY_RESEARCH_POLICY.md：公开事实、推算、类比、假设分别登记；允许缺测时用设计/合同/公开运行数据近似，但不把代理写成实证。沿用D187 PUE/WUE/LF范围；JOYRUN104MW技术子组仅更新边界，不把64MW混合液冷推广至1613MW或假定室外干式散热。来源包含大量旧身份材料，来源条目数不等于独立计量证据。

1. 全229原叶的容量、实现率和原计划日固定。 baseline用已登记存量及稳定LF计全年等效；新增最大准入原容量×实现率。以2026–2030月界、原COD、工作资源交付日和每批准入的一/二周年分割积分。
2. 默认先计划早的叶、再phaseID；每个叶可分批准入。选择这一明确可复算规则，真实客户排序未知。反向排序提供分配敏感性。资源不能将已投运容量默默撤销；既有约束不足只削减服务，保留投运stock和curtailment。
3. 新增准入以各资源最大LF年龄档、最高启动PUE（有启动情景时）、WUE、规划水峰值预留。额定合同MW用PUE×IT，区域发电用稳定LF×PUE×运行峰值1.2，并另留DC对应海淡厂电力（4kWh/m³、配送90%），不重复计入站内PUE。Batam进一步取剩余 horizon 预算最低值防止非DC增长吞噬已预留容量。此规则较只按当前负载准入保守。
4. 实际积分LF从条件准入起算；年龄档是模型电负载，非出租率。planned_age情景固定同一准入stock仅换计龄起点；等待量相同，用电/水变化可归于时钟规则。基线年龄未知，取稳定期。
5. 三共有系统含21范围/66叶；Kulai父池和West串联；IWK父进料和两个净产品接口串联；AirTrunk独立WPP；Nongsa/Kabil分池。NDP/Altiva/BW主参考嵌套合同天花板不相加。NDP非重叠、馈线冗余、SWRO进料口径另算。
6. DayOne Johor不映入Semangar。KTP40%容量份额是假设，25%/50%敏感性；只约束匹配河水链。NTP市政净配额和送电MW未知，保留充分交付代理，缺口仍重要。MSFusion1.06MLD/300MW工作2028交付；TM280MW工作2026.9；Emp145MW工作2026.75；这些日期不是新确认通电。
7. 参考区域硬约束只设Batam。880.8MW为已经可用，不再次打基线可用率；新厂名义量×90%，Tanjung300×75%归Batam，15%备用，非DC基线=761−参考DC运行峰值，非DC年增3%。采用基线/峰值异期近似；不代表工程潮流或N−1验证。Sagulung/Kabil环境审批采购不证明将按假设COD投运。旧400/860规划范围未桥接，不叠加；Maxpower150租赁假设已包含基线。海淡供电按DC用水所需厂侧产品量，无证据的非DC海淡用电未额外填入。
8. SG最新版EMA官方有效供给/上下需求独立筛查，官方已含DC与命名电厂；不加本库存，不把所有registeredMW当firm。RFP红线提取有旧新成对值，取修订后后一值，以供给/峰值−1复核公布reserve四舍五入。原PDF本地下载返回空白页，保留失败文件；web完整页文本可追溯，不能声称本地完整PDF已获。
9. Johor采用全国接入口径的条件预算代理，主参考只筛查；额外johor_connection_gate情景把4.5GW×68%加全国1GW/年×68%作投运额定MW约束。68%是已签份额，迁移到已连接和未来需假设；850MW为2025年12月全国点负载，不是Johor或年度LF。2030 ESA5.644GW存量承诺和持续新签未单独当硬天花板。
10. 低/高、旱期、技术、分配、日期是确定性情景，互不保证排序或概率。低水技术仅共享新增WUE≤.1、PUE+.1/.15；供给等待变化和能水效率交换分别读。计划与交付账差值可包含年龄、服务削减及交付后移，不能标节能收益。所有供给proxy固定，不随高端需求自动扩容。

重建：python src/assemble_water_energy_delivery.py → python src/build_water_energy_delivery.py → python src/check_water_energy_delivery.py。全部情景CSV与工作假设JSON可复算；Excel参考诊断筛选见00。图PDF/300dpiPNG、CSV/JSON与说明齐备。原IT、政策和D184–D187登记成果按哈希验证保持。
'''
 (O/'REVIEW.md').write_text(method)
 body='<html><meta charset="utf-8"><title>Water–Energy delivery D188</title><style>body{max-width:1100px;margin:40px auto;font-family:Arial;line-height:1.7;color:#26343d}img{width:100%}pre{white-space:pre-wrap}</style><h1>SG / JOHOR / BATAM 水电交付与负载联动</h1><p><a href="SG_JOHOR_BATAM_WATER_ENERGY_DELIVERY.xlsx">27页Excel</a> · <a href="CONCLUSIONS.md">主要判断</a> · <a href="REVIEW.md">方法与边界</a> · <a href="DATA_AND_OUTPUTS.zip">数据包</a></p><img src="DELIVERY_ANNUAL.png"><img src="DELIVERY_SENSITIVITY.png"><pre>'+html.escape((O/'CONCLUSIONS.md').read_text())+'</pre></html>'
 (O/'INDEX.html').write_text(body)
if __name__=='__main__':main()
