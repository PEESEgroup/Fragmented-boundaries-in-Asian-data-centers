"""D192 Batam-only resource closure. Read D189/D188; never publish historical layers."""
from pathlib import Path
from collections import defaultdict
import csv, json, copy, hashlib, math, sys
import numpy as np
from scipy.optimize import linprog
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
import build_water_energy_integrated as parent
import build_water_energy_delivery as base
import build_water_energy_evidence as previous
from build_batam_water_verification_20261008 import render_md

R=Path(__file__).resolve().parents[1]
D=R/'cities/batam/data/batam_resource_closure_20261008'
O=R/'cities/batam/outputs'
NAME='BATAM_RESOURCE_PHASE_RANGE_20261008'
CORE=['conservative','reference','favorable']

def dump(path,value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')

def write(name,rows):
    fields=list(dict.fromkeys(k for row in rows for k in row)) or ['status']
    with (D/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
        for row in rows:
            w.writerow({k:json.dumps(v,ensure_ascii=False) if isinstance(v,(dict,list)) else v for k,v in row.items()})

def preserve():
    path=D/'preservation.json'
    if path.exists():return json.load(open(path))
    olddir=R/'cities/batam/data/batam_power_verification_20261008'
    out=json.load(open(olddir/'preservation.json'))
    man=json.load(open(olddir/'manifest.json'))
    for item in man['outputs']:
        out[item['path']]=item['sha256']
    for p in [olddir/'manifest.json',R/'data/current_water_energy_results.json']:
        out[str(p.relative_to(R))]=base.sha(p)
    dump(path,out);return out

def research():
    power=json.load(open(R/'cities/batam/data/batam_power_verification_20261008/research.json'))
    water=json.load(open(R/'cities/batam/data/batam_water_verification_20261008/research.json'))
    sources=[]
    for layer,obj,ids in [('D191',power,['P01','P03','P04','P05','P06','P07','P08','P09','P10','P11','P12','P13','P14','P16','P17','P18','P19','P21','P22','P23','P24','P25','P26','P27','P28','P29','P31']),('D190',water,['S01','S02','S03','S04','S05','S06','S07','S08','S09','S10','S19'])]:
        for s in obj['sources']:
            if s['source_id'] not in ids:continue
            q=copy.deepcopy(s);q['source_id']=layer+':'+s['source_id'];q['reuse_boundary']='Read prior curated record and archived original; no new visit claimed unless C-source logged'
            prefix=f'cities/batam/data/batam_{"power" if layer=="D191" else "water"}_verification_20261008/'
            q['local_capture']=';'.join(prefix+v for v in q.get('local_capture','').split(';') if v)
            sources.append(q)
    new=[
      ('C01','Empyrean issuer RNS operational update','Empyrean / RNS via Investegate','2026-09-17','https://www.investegate.co.uk/announcement/rns/empyrean-energy--eme/operational-update/9777243','issuer-authored full RNS body, mirrored; AI summary excluded','EME_RNS_20260917','raw/Empyrean_RNS_20260917.html'),
      ('C02','Official LSE record of same RNS','London Stock Exchange','2026-09-17','https://www.londonstockexchange.com/news-article/market-news/operational-update/17791956','indexed title/date; dynamic body empty; not separate corroboration','EME_RNS_20260917','raw/web06.json;raw/web07.json'),
      ('C03','PLN DayOne 511MVA customer agreement','PLN Batam','2026-04-17','https://www.plnbatam.com/pln-batam-dan-dayone-wujudkan-data-center-terbesar-di-indonesia-perkuat-kota-batam-sebagai-destinasi-utama-investasi-industri-digital/','primary full HTML','PLN_DAYONE_20260417','raw/PLN_DayOne_20260417.html'),
      ('C04','Neutra BTM1 target operational 2026 and sales','Telkom','2026-06-05','https://aro.telkom.co.id/sites/berita/id_ID/news/data-center-terisi-penuh-sebelum-beroperasi-telkom-percepat-ekspansi-kapasitas-neutradc-di-batam-3797','primary full HTML; bookings not electrical load or actual RFS','TELKOM_BTM1_20260605','raw/Telkom_BTM1_June.html'),
      ('C05','PLN Batam 2025 annual report landing page','PLN Batam','2026-07-15','https://www.plnbatam.com/2025-acceleration-of-infrastructure-development-to-support-growth-demand/','landing page only; annual-report request link, no full report read','PLN_AR2025','raw/web11.json'),
      ('C06','Tie-in agreement and pipeline procurement','PLN EPI','2026-02-03','https://plnepi.co.id/media-informasi/ruang-media/siaran-pers/pln-epi-sepakati-perjanjian-penyambungan-pipa-dengan-operator-west-natuna-group-pastikan-konstruksi-proyek-pipa-wnts-pemping-dapat-segera-dimulai','primary indexed text','PLNEPI_TIA20260203','raw/web01.json'),
      ('C07','WNTS-Pemping EPCI scope','Timas','undated','https://www.timas.com/?trk=public_post-text','contractor indexed project scope; no COD proved','TIMAS_WNTS','raw/web03.json;raw/web05.json'),
    ]
    for sid,title,publisher,date,url,status,family,capture in new:
        sources.append(dict(source_id=sid,title=title,publisher=publisher,published_on=date,url=url,read_status=status,evidence_family=family,local_capture=capture,accessed_on='2026-10-08',reuse_boundary='new bounded online check'))
    facts=[
      ('F01','system geography','880.8 MW available and 761 MW peak are shared Batam–Bintan March2026 snapshot','D191:P01','A: snapshot / C: transfer to forecast','Use common pool; subtract ALL other shared-system load including Bintan; not single-island headroom'),
      ('F02','pipeline commissioning','September/October2026 projected; ORF ready and commissioning gas are prerequisites','C01;C02;D191:P23','B: advanced work / C: actual commissioning','Supersedes expired July target; actual completion remains unknown as of Oct8'),
      ('F03','Mako first gas','Q42027 reiterated Sep17; contracts/LOAs cover90% capital contracts','C01;D191:P24','B: contracted development / C: future delivery','90% is commercial contracting coverage, not physical progress; no gas-to-MW shortcut'),
      ('F04','Tanjung first stage','300MW=2x150 under construction; PLN purchasing MoU only;33MVA grid-to-plant backfeed','D191:P06;D191:P07;D191:P08','B: plant construction / D: export allocation','Export not confirmed; core share0/50/75% is analyst parameter; 100% separate stress'),
      ('F05','Batam#1','120MW EPC/finance/first piling; March2028 public target versus September2028 EPC end','D191:P03;D191:P04;D191:P05','B: signed EPC and physical start','Core readiness2028.25/2028.75/2029.25; max with gas/network dates'),
      ('F06','Batam#2 identity','150MW EPC procurement; Kabil150 candidate match; no award/COD confirmed','D191:P09;D191:P10','C: procurement / D: schedule','One150 node; no second separate Kabil150 addition; core2028.75/2029.5/2030.25'),
      ('F07','Sagulung150','AMDAL consulting procurement distinct from90MW rental; no EPC verified','D191:P09;D191:P11','C: environmental procurement / D: COD','Core2029.5/2030.25/2031.5; excluded from core lower through2030'),
      ('F08','rental and solar','90/50/30 rental tenders and100MWac solar retender; replacement/net increment unknown','D191:P11;D191:P12;D191:P13;D191:P14;D191:P21','C: tender / D: firm net increment','Reference incremental firm contribution0; not a factual claim that procurement has zero MW'),
      ('F09','transmission','DayOne150kV UGC+2bay September procurement and Nongsa reconductoring June procurement','D191:P18;D191:P19;C03','C: procurement / D: delivery tranches','Voltage/bays are not MW. Customer tranches below are explicit commissioning assumptions'),
      ('F10','customer contracts','NDP1064MVA ceiling; Neutra up to90MVA staged2025–28; Altiva2x345MVA; DayOne511MVA','D191:P25;D191:P26;D191:P27;D191:P28;D191:P29;C03','B: signed ceiling / D: effective date and redundancy','Nested NDP ceiling; customer MW not new generation; PF assumptions kept separate'),
      ('F11','water size and timing','Nongsa400L/s product working basis/Kabil350L/s; combined750; government2–3year window','D190:S02;D190:S03;D190:S04','B/C: planning quantity / D: actual delivery','2028.75 central calendar proxy;2027.75 faster alternatives;2029.75 slower; no NTP or acceptance proved'),
      ('F12','bridge water','KIIE gross7.2MLD=5.2 own+2.0 BP; all industries; tenant DC headroom unknown','D190:S08;D190:S09;D190:S06;D190:S10','B: estate published gross / D: DC allocation','Only5.2 private-gross base used for bridge;0/25/50% DC fractions before losses, not observed flow'),
    ]
    observations=[dict(observation_id=i,field=f,finding=v,source_ids=src,evidence_strength=g,adoption=a) for i,f,v,src,g,a in facts]
    closures=[
      ('G01','Batam–Bintan vs Batam inventory','analytically_closed','Use shared supply and peak, then remove modeled Batam DC baseline from shared peak; residual includes Bintan and all unlisted loads','F01','Grid coupling and snapshot transfer remain assumptions'),
      ('G02','Pipeline expired July target','updated_schedule_not_actual','New September/October target and dependencies obtained','F02','No public actual gas acceptance obtained'),
      ('G03','Mako capital progress / first gas','evidence_strengthened','September issuer announcement confirms commercial workstream progress and Q42027 target','F03','Gas allocation per turbine and first delivery unknown'),
      ('G04','Tanjung net export','estimated_not_factually_closed','0/50/75% core shares and explicit dates; no new firm PJBL found','F04','Firm external MW and park first-use unknown'),
      ('G05','120MW schedule','bounded_engineering_estimate','EPC date anchor plus0–6month delay for core; gas and grid max rule','F05','Actual COD unverified'),
      ('G06','150MW overlap','nonduplication_closed_identity_candidate','One #2/Kabil150 node; Sagulung separately counted','F06;F07','#2 site matching and both COD unknown'),
      ('G07','rental/PV incremental firm','disposed_no_core_increment','Leave unquantified rental/PV net firm increments out of reference','F08','Net replacement and storage/availability unknown'),
      ('G08','customer phased energisation','estimated_not_factually_closed','Stage MVA ceilings and gate dates; nested overlap and N-1 tested','F09;F10','No actual trench/bay/transformer acceptance or tranche ledger'),
      ('G09','SWRO competing sizes','version_disposition_closed','400+350 core;700Kabil alternative replaces350;1200 alternative not added','F11','EPC/start/delivery still estimated'),
      ('G10','temporary Kabil water','estimated_not_factually_closed','0 to2.47MLD DC bridge based only on private5.2MLD and explicit allocation/loss','F12','Other-industry current load and tenant delivery unknown'),
      ('G11','2030 service vs waiting','quantitative_closed_conditionally','Joint and power-only40-leaf simulations, priority and demand sensitivities','F01–F12','No calibrated probability or forecast of observed delay'),
      ('G12','latest annual report / interconnector','bounded_search_exhausted','2025 annual report landing only offers request; official future interconnector versions conflicting, no pre2031 reference addition','C05;D191:P16;D191:P17','No communications sent; full annual report not obtained'),
    ]
    gap=[dict(gap_id=i,field=f,status=s,disposition=d,observation_ids=o,remaining=r) for i,f,s,d,o,r in closures]
    dump(D/'research.json',dict(decision_id='D192',as_of='2026-10-08',sources=sources,observations=observations,gap_disposition=gap))
    return sources,observations,gap

def scenarios(cfg,old):
    ref={**previous.cases(cfg,old)[0], 'scenario':'reference','label':'参考','family':'core','tanjung_batam_share':.5,'tanjung_COD':2027.75,'tanjung_unit2_COD':2028.25,'batam1_COD':2028.75,'kabil_generation_COD':2029.5,'sagulung_COD':2030.25,'gas_ready':2028.,'grid_ready':2027.5,'swro_date':2028.75,'bridge_share':.25,'bridge_delivery':.9,'connection_path':'reference','rain_shortfall':True,'power_only':False,'future_horizon':2031.,'export_availability':.9,'gas_availability':.9,'base_retention':1.}
    low={**ref,'scenario':'conservative','label':'保守交付','tanjung_batam_share':0.,'tanjung_COD':2028.5,'tanjung_unit2_COD':2029.,'batam1_COD':2029.25,'kabil_generation_COD':2030.25,'sagulung_COD':2031.5,'gas_ready':2029.,'grid_ready':2028.,'swro_date':2029.75,'bridge_share':0.,'bridge_delivery':.8,'connection_path':'conservative','swro_share':.5,'network_delivery':.8,'batam_other_growth':.04,'export_availability':.85,'gas_availability':.85}
    high={**ref,'scenario':'favorable','label':'较顺利交付','tanjung_batam_share':.75,'tanjung_COD':2027.,'tanjung_unit2_COD':2027.25,'batam1_COD':2028.25,'kabil_generation_COD':2028.75,'sagulung_COD':2029.5,'gas_ready':2027.75,'grid_ready':2027.,'swro_date':2027.75,'bridge_share':.5,'bridge_delivery':.95,'connection_path':'favorable','swro_share':.9,'network_delivery':.95,'batam_other_growth':.02,'batam_reserve':.1,'export_availability':.95,'gas_availability':.95}
    for s in [low,ref,high]:s.update(snapshot_anchor=2026.25,baseline_DC_transfer=1.)
    out=[low,ref,high]
    for s in [low,ref,high]:
        out.append({**s,'scenario':s['scenario']+'_priority_reverse','family':'expanded_priority','admission_order':'reverse'})
    for s in [low,ref,high]:
        for lf in ['low','high']:
            out.append({**s,'scenario':s['scenario']+'_LF_'+lf,'label':s['label']+' LF '+lf,'family':'expanded_LF','lf_mode':lf})
    for s in [low,ref,high]:out.append({**s,'scenario':s['scenario']+'_power_only','label':s['label']+'：水无限制反事实','family':'power_only','power_only':True})
    def add(name,family,**kw):out.append({**ref,**kw,'scenario':name,'label':name,'family':family})
    add('export_zero','Tanjung外售份额',tanjung_batam_share=0.)
    add('export_75','Tanjung外售份额',tanjung_batam_share=.75)
    add('export_100_stress','outside_core',tanjung_batam_share=1.)
    add('gas_late','燃气链',gas_ready=2029.5)
    add('gas_shortfall','燃气链',gas_availability=.65)
    add('gas_no_new_stress','outside_core',gas_availability=0.)
    add('tanjung_one_year_late','工程日期',tanjung_COD=2028.75,tanjung_unit2_COD=2029.25)
    add('120_late','工程日期',batam1_COD=2029.75)
    add('150_absent','150节点',batam2_MW=0.)
    add('sagulung_absent','150节点',sagulung_COD=2032.)
    add('growth_zero','其他系统负荷',batam_other_growth=0.)
    add('growth_six','其他系统负荷',batam_other_growth=.06)
    add('reserve_ten','备用政策',batam_reserve=.1)
    add('reserve_twenty','备用政策',batam_reserve=.2)
    add('base_retention95','既有供给留存',base_retention=.95)
    add('baseline_transfer75','基准负荷日期迁移',baseline_DC_transfer=.75)
    add('strong_projects_only','outside_core',tanjung_batam_share=0.,batam2_MW=0.,sagulung_COD=2032.)
    add('water_fast','SWRO日期',swro_date=2027.75)
    add('water_late','SWRO日期',swro_date=2029.75)
    add('no_bridge','临时水份额',bridge_share=0.)
    add('bridge_half','临时水份额',bridge_share=.5,bridge_delivery=.95)
    add('kabil700_alternative','outside_core',kabil700=True,swro_date=2027.75)
    add('altiva_N1','园区连接',altiva_N1=True)
    add('connection_late','园区连接',connection_path='conservative')
    add('priority_reverse','排队规则',admission_order='reverse')
    add('short_reservation','预留时域',future_horizon=2029.)
    add('lf_low','运行参数',lf_mode='low')
    add('lf_high','运行参数',lf_mode='high')
    add('pue_low','运行参数',pue_mode='low')
    add('pue_high','运行参数',pue_mode='high')
    add('wue_low','运行参数',wue_mode='low')
    add('wue_high','运行参数',wue_mode='high')
    return out

class Model(previous.Model):
    def __init__(self,p,old,cfg,s):
        super().__init__(p,old,cfg,s)
        self.path=s['connection_path']
        paths={
          'conservative':{'ndp':[(2027.5,389),(2029.,1064)],'kabil':[(2028.,150),(2029.,300),(2030.,511)],'neutra':[(2027.25,30),(2028.,60),(2029.,90)],'altiva':[(2029.5,345),(2031.,690)]},
          'reference':{'ndp':[(2026.75,389),(2027.5,1064)],'kabil':[(2027.5,150),(2028.5,300),(2029.,511)],'neutra':[(2026.875,30),(2027.5,60),(2028.5,90)],'altiva':[(2028.5,345),(2029.,690)]},
          'favorable':{'ndp':[(2026.5,389),(2027.,1064)],'kabil':[(2027.125,150),(2027.875,300),(2028.5,511)],'neutra':[(2026.75,30),(2027.5,60),(2028.,90)],'altiva':[(2028.,345),(2028.5,690)]}}
        self.connections=paths[self.path]
        # Add exact synthetic event dates to the inherited event heap, no quantity booking.
        events=self.generation(s)+[(s['swro_date'],0,0,'SWRO')]
        for key,seq in self.connections.items():events.extend((t,0,0,key) for t,_ in seq)
        for i,(date,_,_,_) in enumerate(events):
            self.assets['EVENT_'+str(i)]=dict(reference_COD=date,resource='power',quantity=0.)
        self.native_water_floor=self.qty('NONGSA_TEMP')
        ng=old['systems'][-1]['project_ids']
        self.nongsa_ids=[pid for pid in ng if pid not in ['BPP003','BPP006']]
        self.bridge=5.2*s['bridge_share']*s['bridge_delivery']

    def generation(self,s):
        gas=lambda date:max(date,s['gas_ready'],s['grid_ready'])
        return [(max(s['tanjung_COD'],s['grid_ready']),150,s['tanjung_batam_share']*s['export_availability'],'TANJUNG_U1'),(max(s['tanjung_unit2_COD'],s['grid_ready']),150,s['tanjung_batam_share']*s['export_availability'],'TANJUNG_U2'),(gas(s['batam1_COD']),120,s['gas_availability'],'BATAM1_120'),(gas(s['kabil_generation_COD']),s['batam2_MW'],s['gas_availability'],'BATAM2_150'),(gas(s['sagulung_COD']),150,s['gas_availability'],'SAGULUNG_150')]

    def bat_capacity(self,t,s):
        supply=s['batam_base_available_MW']*s['base_retention']
        supply+=sum(mw*share for date,mw,share,key in self.generation(s) if t+1e-9>=date)
        other=(s['batam_base_peak_MW']-self.base_ref_dc_bat*s['baseline_DC_transfer'])*(1+s['batam_other_growth'])**max(0,t-s['snapshot_anchor'])
        return max(0.,supply/(1+s['batam_reserve'])-other),supply,other

    def tranche(self,key,t):
        return max([mva for date,mva in self.connections[key] if t+1e-9>=date]+[0.])

    def constraints(self,t,s,stable):
        rows=super().constraints(t,s,stable)
        for c in rows:
            k=c['constraint_id']
            if k=='BATAM_REGIONAL_POWER':
                horizon=max(t,s['future_horizon']-1e-8)
                dates=[t,horizon]+[date-1e-7 for date,_,_,_ in self.generation(s) if t<date<horizon]
                c['cap']=min(self.bat_capacity(z,s)[0] for z in dates)
                c['physical_cap']=self.bat_capacity(t,s)[0]
                c['basis']='D192 shared-system budget; all other loads incl Bintan; steady LF/PUE; future growth floor; gas/grid max; SWRO electric reserve included'
            elif k=='NDP_POWER':
                baseline=sum(self.qty('BASE_POWER_'+pid) for pid in self.nongsa_ids)
                c['cap']=c['physical_cap']=max(baseline,self.tranche('ndp',t)*.9)
                c['basis']='D192 staged analyst MVA ceiling*PF.9; nested Altiva/BW; not generation or measured tranche'
            elif k=='KABIL_POWER':
                c['cap']=c['physical_cap']=self.tranche('kabil',t)*.88
                c['basis']='D192 511MVA contract ceiling*PF.88 with analyst150/300/511 effective tranches'
            elif k=='NEUTRA_POWER':
                c['cap']=c['physical_cap']=self.tranche('neutra',t)*.9
                c['basis']='D192 up to90MVA known staged2025–28; analyst30/60/90 tranches*PF.9'
            elif k=='ALTIVA_POWER':
                mva=self.tranche('altiva',t)
                if s.get('altiva_N1'):mva=min(mva,345)
                c['cap']=c['physical_cap']=mva*.95
                c['basis']='D192 two345MVA feeder-ceiling; analyst partial energisation; N-1 separate case; nested in NDP'
            elif k in ['NONGSA_SWRO','KABIL_SWRO']:
                nongsa=k=='NONGSA_SWRO'; floor=self.native_water_floor if nongsa else self.bridge
                # Alternative only REPLACES Kabil350, never adds another700.
                gross=(400 if nongsa else 700 if s.get('kabil700') else 350)*.0864
                cap=gross*s['swro_share']*s['network_delivery'] if t+1e-9>=s['swro_date'] else floor
                c['cap']=c['physical_cap']=max(floor,cap)
                # Remove inherited unfounded5% rain-water credit; all required direct water reserved.
                mask=np.array([pid in (self.nongsa_ids if nongsa else ['BPP003','BPP006']) for pid in self.ids])
                c['co']=stable[:,0]*stable[:,2]*.024*s['water_peak']*mask
                c['basis']='D192 product L/s*.0864*DC share*delivery; no intake recovery multiplier; private bridge NOT added to SWRO; no rain credit'
        # Projects outside named shared parks inherit unquantified local adequacy, still regional gate.
        return [c for c in rows if np.any(c['co']>0) and (not s['power_only'] or c['resource']=='power')]

def assumptions(ss):
    ref=next(s for s in ss if s['scenario']=='reference')
    low=next(s for s in ss if s['scenario']=='conservative');high=next(s for s in ss if s['scenario']=='favorable')
    params=[
      ('batam_base_available_MW','MW','A historical / C forward','D191:P01','880.8 historical available not nameplate; core retains it,95% retention sensitivity'),
      ('batam_base_peak_MW','MW','A historical / C timing','D191:P01','761 shared peak; subtraction of Batam modeled baseline128.001 is C proxy, not separate meter'),
      ('snapshot_anchor','decimal year','C calendar proxy','D191:P01','March2026 snapshot growth anchor approximated by2026.25; not January or October measurement'),
      ('baseline_DC_transfer','fraction','D time-boundary transfer','D191:P01;D187:phase_parameters','October native current DC peak proxy transferred to March for residual;75% sensitivity measures temporal mismatch'),
      ('batam_other_growth','fraction/year','D analyst','D191:P01;D192:F01','2/3/4% core;0/6% sensitivity. Includes Bintan and all unlisted loads; do not use total DC-driven15% growth'),
      ('batam_reserve','fraction','D analyst','METHOD','10–15% core;20% sensitivity; supply divided by1+r; reserve is policy choice'),
      ('tanjung_batam_share','fraction','D allocation','D191:P07','0/50/75% export core; conditional MoU;100% outside-core stress; no probabilities'),
      ('export_availability','fraction','D dispatch/maintenance','METHOD','85–95% available contribution once effective export ready'),
      ('tanjung_COD','decimal year','B construction / D export COD','D191:P06;D191:P08','Plant end2026 target not net-export COD; staged working dates'),
      ('tanjung_unit2_COD','decimal year','D staged assumption','D191:P08','2x150 known, separate second-unit date not disclosed'),
      ('batam1_COD','decimal year','B EPC / C timing','D191:P03;D191:P04','120 strongest new-generation date;March/Sep2028 official versions, delayed core+6months'),
      ('kabil_generation_COD','decimal year','C tender / D timing','D191:P10','150 node only once; procurement-to-operation2.5–4years working window'),
      ('sagulung_COD','decimal year','C AMDAL / D timing','D191:P09','Lower beyond2030;central2030Q2, faster2029H2; no EPC inferred as signed'),
      ('gas_ready','decimal year','B development / D plant delivery','C01;D191:P24','Q42027 firstgas target;pipeline2026 separate; core fuel-ready2027.75/2028/2029'),
      ('grid_ready','decimal year','C engineering / D timing','D191:P18;D191:P19','Regional export/newgeneration ready proxy; customer-specific tranches separate'),
      ('gas_availability','fraction','D fuel and unit availability','METHOD','85/90/95% net increment; gas65% andzero-new stress separately'),
      ('swro_date','decimal year','C planning / D delivery','D190:S02;D190:S05;D190:S06','2028.75 central government2–3year calendar;fast2027.75 andslow2029.75 conditional'),
      ('swro_share','fraction','D tenant allocation','D190:S04','50/75/90% assumed DC net-allocation; not water contract'),
      ('network_delivery','fraction','D loss and availability','METHOD','80/90/95% working delivery, also affects offsite SWRO electric reserve'),
      ('bridge_share','fraction of5.2 private MLD','D allocation','D190:S08','0/25/50%: no measured spare water; BP2.0 not booked into bridge'),
      ('bridge_delivery','fraction','D losses','METHOD','bridge0/1.17/2.47MLD. Nongsa floor1.8786 is modeled baseline adequacy, no expansion before SWRO'),
      ('connection_path','tranche path','B ceilings / D calendar and tranche size','D191:P25;D191:P26;D191:P27;D191:P28','See connection_tranches.csv; PFNDP.9/Kabil.88/Neutra.9/Altiva.95 analyst; ceilings nested'),
      ('future_horizon','decimal year','D adequacy rule','D188:METHOD','Until start2031 reserve each admitted MW at mature LF/PUE; shorter horizon sensitivity; avoid new-load curtailment'),
      ('lf_mode','mode','D ramp proxy','D187 ramps','Reference matureLF.6/.65/.75 by profile; bookings not LF. Low/high separate, no probability'),
      ('pue_mode','mode','C project/analogue','D187 phase_parameters','Unchanged referencePUE generally1.3–1.4;1.6 small legacy. Separate inherited low/high'),
      ('wue_mode','mode','D cooling proxy','D187 phase_parameters','Unchanged WUE mostly.89/1.2/1.5L/kWhIT; not meter. Separate inherited low/high'),
    ]
    out=[dict(parameter=k,unit=u,conservative=low[k],reference=ref[k],favorable=high[k],strength=g,source_ids=src,assumption_boundary=b) for k,u,g,src,b in params]
    out.extend([dict(parameter='rentals_PV_interconnection_netfirm',unit='MW',conservative=0,reference=0,favorable=0,strength='C tender / D net firm',source_ids='D191:P11;D191:P12;D191:P13;D191:P21;D191:P16;D191:P17',assumption_boundary='Zero BOOKING until net firm scope resolves; unknown actual increment not filled as factual0')])
    return out

def run():
    D.mkdir(exist_ok=True,parents=True);protected=preserve()
    sources,observations,gaps=research()
    old=json.load(open(R/'data/water_energy_integrated_v1/decisions.json'));cfg=json.load(open(R/'data/water_energy_delivery_v1/decisions.json'))
    allp,*_=parent.make_parameters(parent.read(R/'data/water_energy_base_v1/phase_base.csv'),old)
    pp=[p for p in allp if p['region']=='BATAM'];ss=scenarios(cfg,old)
    annual=[];births=[];usage=[];steps=[];supply=[];assets=[];tranches=[];params=[];relaxation=[]
    for p in pp:
        vals={**p};vals['LF_ranges']=old['ramps'][p['ramp_profile']];params.append(vals)
    for s in ss:
        model=Model(pp,old,cfg,s);ar,br,ur,st=model.run(s,detail=s['scenario'] in CORE or s['scenario']=='reference_power_only')
        for r in ar:r.update(source_keys='D192:assumptions;D190;D191;D187:phase_parameters',evidence_boundary='conditional estimation;not verified actual commissioning',water_routing_boundary='inherited source-type breakdown not adopted D192; use direct total only')
        # Inherited calendar-source routing would label SWRO in2028 before actual scenario COD.
        # Exclude those route columns from D192 rather than publish false source accounting.
        for r in ar:
            for k in parent.TYPES:r.pop(k+'_ML',None)
        annual+=ar;births+=br;usage+=ur;steps+=[r for r in st if r['region']=='BATAM']
        if s['scenario'] in CORE:
            for year in range(2026,2031):
                yearrows={r['phase_id']:r for r in ar if r['year']==year}
                admitted=np.array([yearrows[p['phase_id']]['commissioned_end_IT_MW'] for p in pp])
                requested=np.array([yearrows[p['phase_id']]['planned_end_IT_MW'] for p in pp])
                power=[r for r in model.constraints(year+1-1e-8,s,model.stable(s)) if r['resource']=='power']
                A=np.array([r['co'] for r in power]);caps=np.array([r['cap'] for r in power]);remaining=np.maximum(0.,caps-A@admitted)
                opt=linprog(-np.ones(len(pp)),A_ub=A,b_ub=remaining,bounds=list(zip(np.zeros(len(pp)),np.maximum(0.,requested-admitted))),method='highs')
                if not opt.success:raise ValueError(opt.message)
                relaxation.append(dict(scenario=s['scenario'],year=year,joint_commissioned_IT_MW=float(admitted.sum()),additional_water_relaxed_IT_MW=float(opt.x.sum()),paired_water_relaxed_IT_ceiling_MW=float(admitted.sum()+opt.x.sum()),inherited_stock_over_future_cap=bool(np.any(A@admitted>caps+1e-6)),boundary='year-end maximisation of additional IT, holding all joint admissions; power constraints and SWRO electricity retained; not alternative chronological commissioning'))
        for date,mw,factor,key in model.generation(s):assets.append(dict(scenario=s['scenario'],asset_id=key,nameplate_MW=mw,eligible_net_MW=mw*factor,effective_COD=date,date_role='conditional estimate; max with fuel/network readiness'))
        if s['scenario'] in CORE:
            for key,seq in model.connections.items():
                for date,mva in seq:tranches.append(dict(scenario=s['scenario'],connection=key,effective_COD=date,cumulative_MVA=mva,evidence_boundary='analyst tranches within public ceiling; not disclosed individual tranches'))
        for year in range(2026,2031):
            t=year+1-1e-8;budget,pool,other=model.bat_capacity(t,s);cs=model.constraints(t,s,model.stable(s));water={r['constraint_id']:r['physical_cap'] for r in cs if r['resource']=='water'}
            supply.append(dict(scenario=s['scenario'],year=year,shared_available_supply_MW=pool,other_system_peak_MW=other,DC_power_budget_MW=budget,reserve_fraction=s['batam_reserve'],DC_future_reserved_budget_MW=next(c['cap'] for c in cs if c['constraint_id']=='BATAM_REGIONAL_POWER'),nongsa_deliverable_water_MLD=water.get('NONGSA_SWRO'),kabil_deliverable_water_MLD=water.get('KABIL_SWRO'),water_boundary='park DC allocation assumption, SWRO replaces bridge; Nongsa baseline floor modeled',geography='Batam–Bintan shared supply and other loads; modeled DC inventory Batam only'))
        print(s['scenario'],'complete',flush=True)
    # Group using own metric set because inherited source-route columns were deliberately removed.
    metrics=[k for k in base.FIELDS if not any(k==t+'_ML' for t in parent.TYPES)]
    def group(rows,keys):
        out={}
        for r in rows:
            k=tuple(r[q] for q in keys)
            if k not in out:out[k]={**dict(zip(keys,k)),**dict.fromkeys(metrics,0.),'leaf_rows':0}
            for q in metrics:out[k][q]+=r[q]
            out[k]['leaf_rows']+=1
        return list(out.values())
    reg=group(annual,['scenario','year']);projects=group(annual,['scenario','project_id','year'])
    envelopes=[];phase_envelopes=[]
    for year in range(2026,2031):
        rows=[r for r in reg if r['year']==year and r['scenario'] in CORE];rr=next(r for r in rows if r['scenario']=='reference');pw=next(r for r in relaxation if r['year']==year and r['scenario']=='reference')
        row=dict(year=year,planned_IT_MW=rr['planned_end_IT_MW'])
        for k in ['commissioned_end_IT_MW','waiting_end_IT_MW','service_end_IT_MW','curtailed_end_IT_MW','facility_electricity_GWh','annual_mean_water_MLD']:
            row[k+'_lower']=min(r[k] for r in rows);row[k+'_reference']=rr[k];row[k+'_upper']=max(r[k] for r in rows)
        row['power_only_commissioned_end_IT_MW']=pw['paired_water_relaxed_IT_ceiling_MW']
        row['power_only_waiting_end_IT_MW']=rr['planned_end_IT_MW']-pw['paired_water_relaxed_IT_ceiling_MW']
        row['water_relaxed_additional_IT_MW']=pw['additional_water_relaxed_IT_MW'];row['range_type']='coherent supply-path envelope at reference LF/PUE/WUE;not CI; power_only columns mean paired static ceiling'
        expanded=[r for r in reg if r['year']==year and (r['scenario'] in CORE or next(s['family'] for s in ss if s['scenario']==r['scenario'])=='expanded_LF')]
        for k in ['commissioned_end_IT_MW','waiting_end_IT_MW']:
            row['supply_LF_expanded_'+k+'_lower']=min(r[k] for r in expanded);row['supply_LF_expanded_'+k+'_upper']=max(r[k] for r in expanded)
        envelopes.append(row)
        for p in pp:
            rows=[r for r in annual if r['year']==year and r['phase_id']==p['phase_id'] and r['scenario'] in CORE];rr=next(r for r in rows if r['scenario']=='reference')
            row=dict(year=year,project_id=p['project_id'],project_name=p['project_name'],phase_id=p['phase_id'],phase_name=p['phase_name'],capacity_role=p['capacity_role'],native_IT_MW=p['native_IT_MW'],native_reference_fraction=p['native_reference_fraction'],native_planned_COD=p['COD'],planned_IT_MW=rr['planned_end_IT_MW'])
            for k in ['commissioned_end_IT_MW','waiting_end_IT_MW','service_end_IT_MW','facility_electricity_GWh','annual_mean_water_MLD']:
                row[k+'_lower']=min(r[k] for r in rows);row[k+'_reference']=rr[k];row[k+'_upper']=max(r[k] for r in rows)
            orderrows=[r for r in annual if r['year']==year and r['phase_id']==p['phase_id'] and (r['scenario'] in CORE or r['scenario'] in [case+'_priority_reverse' for case in CORE])]
            for k in ['commissioned_end_IT_MW','waiting_end_IT_MW']:
                row['priority_expanded_'+k+'_lower']=min(r[k] for r in orderrows);row['priority_expanded_'+k+'_upper']=max(r[k] for r in orderrows)
            row['interval_boundary']='main=min/max3 supply paths FIFO; priority_expanded=3paths x forward/reverse order; phase bounds NOT additive'
            phase_envelopes.append(row)
    opening=[]
    for p in pp:
        for scenario in CORE:
            rows=[r for r in births if r['phase_id']==p['phase_id'] and r['scenario']==scenario];end=next(r for r in annual if r['phase_id']==p['phase_id'] and r['scenario']==scenario and r['year']==2030)
            total=p['native_IT_MW']*p['native_reference_fraction'];isbase=p['capacity_role']=='baseline';full=isbase or end['commissioned_end_IT_MW']>=total-1e-6
            first=2026. if isbase else min([r['conditional_opening'] for r in rows],default=None)
            full_date=2026. if isbase else max([r['conditional_opening'] for r in rows],default=None) if full else None
            opening.append(dict(scenario=scenario,project_id=p['project_id'],phase_id=p['phase_id'],native_planned_COD=p['COD'],first_conditional_opening=first,full_conditional_opening=full_date,commissioned2030_IT_MW=end['commissioned_end_IT_MW'],waiting2030_IT_MW=end['waiting_end_IT_MW'],status='baseline retained' if isbase else 'fully admitted by2030' if full else 'partially admitted;full date right-censored after2030' if first is not None else 'not admitted by2030;right-censored',date_boundary='analytical utility admission dates, not actual RFS; baseline2026 only model start'))
    scenario_metrics=[]
    for s in ss:
        rr=[r for r in reg if r['scenario']==s['scenario']];end=next(r for r in rr if r['year']==2030)
        scenario_metrics.append(dict(scenario=s['scenario'],family=s['family'],commissioned2030_IT_MW=end['commissioned_end_IT_MW'],waiting2030_IT_MW=end['waiting_end_IT_MW'],service2030_IT_MW=end['service_end_IT_MW'],waiting2027_2030_MW_year=sum(r['waiting_IT_MW_year'] for r in rr if r['year']>=2027),curtailed2027_2030_MW_year=sum(r['curtailed_IT_MW_year'] for r in rr if r['year']>=2027),facility2030_GWh=end['facility_electricity_GWh'],water2030_MLD=end['annual_mean_water_MLD']))
    reference=next(r for r in scenario_metrics if r['scenario']=='reference');sensitivity=[]
    for r in scenario_metrics:
        if r['family'] in ['core','power_only','outside_core','expanded_LF','expanded_priority']:continue
        sensitivity.append(dict(scenario=r['scenario'],family=r['family'],delta2030_commissioned_IT_MW=r['commissioned2030_IT_MW']-reference['commissioned2030_IT_MW'],delta_waiting2027_2030_MW_year=r['waiting2027_2030_MW_year']-reference['waiting2027_2030_MW_year'],boundary='one-at-a-time deterministic sensitivity, not probability'))
    sensitivity.sort(key=lambda r:-abs(r['delta2030_commissioned_IT_MW']))
    tab=dict(sources=sources,observations=observations,gap_disposition=gaps,assumptions=assumptions(ss),scenario_parameters=ss,phase_parameters=params,generation_assets=assets,connection_tranches=tranches,annual_phase=annual,annual_region=reg,annual_project=projects,annual_range=envelopes,phase_range=phase_envelopes,phase_opening=opening,commissioning_cohorts=births,constraint_usage=usage,regional_intervals=steps,annual_supply=supply,scenario_metrics=scenario_metrics,sensitivity=sensitivity)
    tab['power_relaxation']=relaxation
    for name,rows in tab.items():write(name,rows)
    publish(tab)
    dump(D/'manifest.json',dict(decision_id='D192',as_of='2026-10-08',status='BUILT_PENDING_VALIDATION',scope='40 Batam native IT leaves;2026–2030; separate Batam quantitative layer, all-region D189 unchanged',counts={k:len(v) for k,v in tab.items()},range_boundary='coherent supply scenarios with fixed reference LF/PUE/WUE; deterministic bounds not confidence interval',preservation='preservation.json',inputs=[dict(path=str(p.relative_to(R)),sha256=base.sha(p)) for p in [R/'data/water_energy_base_v1/phase_base.csv',R/'data/water_energy_integrated_v1/decisions.json',R/'data/water_energy_integrated_v1/shared_assets.csv',R/'data/water_energy_delivery_v1/decisions.json',R/'src/build_water_energy_delivery.py',R/'src/build_water_energy_integrated.py',R/'src/build_water_energy_evidence.py',Path(__file__),R/'WATER_ENERGY_RESEARCH_POLICY.md']],outputs=[dict(path=str(p.relative_to(R)),sha256=base.sha(p)) for p in list(D.glob('*.csv'))+list(O.glob(NAME+'*'))],raw_captures=[dict(path=str(p.relative_to(R)),sha256=base.sha(p)) for p in sorted((D/'raw').glob('*')) if p.is_file()],protected_files=len(protected)))

def publish(tab):
    env=tab['annual_range'];ref=next(r for r in tab['scenario_metrics'] if r['scenario']=='reference')
    text='# Batam 水电交付闭合与分期估计范围 · D192\n\n2026-10-08。沿用当前40条Batam IT叶分期、107.1852MW已披露存量及2030原计划1279.1852MW；未改原生项目、容量或计划日。原六表55条包含其他范围记录，不能与40条水电叶分期混作同一分母。\n\n'
    text+='完成的是**证据处置和条件估计的闭合**。尚未核实的外售合同、逐户送电、SWRO验收和临时配额均进入显式假设，没有写成已交付事实。主区间来自三条连贯供给路径，固定参考LF/PUE/WUE；它不是统计置信区间或P10/P90，也不是确定的市场预测。\n\n'
    text+='## 年末估计\n\n单位MW IT。条件投运=在模型供水、园区合同/连接及共有系统净电力约束下可预留的IT容量；waiting=原计划累计−条件投运。已投运基准保留，供给不足引起的服务削减另列。最后一列保持共同路径已准入组合，再解除水限制最大化额外IT，是静态容量上限。\n\n|年份|原计划累计|条件投运范围|参考条件投运|waiting范围|参考waiting|解除水约束上限|\n|---|---:|---:|---:|---:|---:|---:|\n'
    for r in env:text+=f'|{r["year"]}|{r["planned_IT_MW"]:.1f}|{r["commissioned_end_IT_MW_lower"]:.1f}–{r["commissioned_end_IT_MW_upper"]:.1f}|{r["commissioned_end_IT_MW_reference"]:.1f}|{r["waiting_end_IT_MW_lower"]:.1f}–{r["waiting_end_IT_MW_upper"]:.1f}|{r["waiting_end_IT_MW_reference"]:.1f}|{r["power_only_commissioned_end_IT_MW"]:.1f}|\n'
    text+='\n考虑LF也缺少现场证据，另将三供给路径与原LF低/参考/高做九种组合，保留PUE/WUE参考。更宽范围如下，不与主范围混写：\n\n|年|供给×LF条件投运范围MW IT|waiting范围MW IT|\n|---|---:|---:|\n'
    for r in env:text+=f'|{r["year"]}|{r["supply_LF_expanded_commissioned_end_IT_MW_lower"]:.1f}–{r["supply_LF_expanded_commissioned_end_IT_MW_upper"]:.1f}|{r["supply_LF_expanded_waiting_end_IT_MW_lower"]:.1f}–{r["supply_LF_expanded_waiting_end_IT_MW_upper"]:.1f}|\n'
    text+='\n2026为研究截点存量的全年等效和条件计划节点；不能把2026模型结果当成实际全年运营或Oct8已经投运的新增。年度表按年末，提前/延期在phase_opening与commissioning_cohorts中按decimal-year列出。2026.875≈11月中，2028.75≈10月初。\n\n'
    text+='![年度估计与共有系统供给]('+NAME+'.png)\n\n'
    text+='## 分期供给与证据强弱\n\nA=有日期与口径的历史运行快照；B=签约/施工或业主披露的设计上限；C=招标/规划或仍需转译的日期；D=未披露分配/运行参数的分析假设。等级用于区分数值依据，不代表概率或统一的完成率。\n\n|设施/环节|规模与证据|保守→参考→较顺利有效日期/份额|\n|---|---|---|\n'
    text+='|共有电力基准|880.8MW available /761MW peak，A历史、C前推|March2026 Batam–Bintan同边界，既有供给留存假设；95%留存另测|\n|Tanjung Sauh|2×150MW施工B；外售MoU，份额D|外售0/50/75%；U1分别2028.5/2027.75/2027，U2分别2029/2028.25/2027.25；净增另乘85/90/95%|\n|Batam#1|120MW，EPC+融资+first piling B|2029.25/2028.75/2028.25，再取燃气/电网最晚就绪日|\n|Batam#2/Kabil候选|150MW，EPC招标C，日历D|2030.25/2029.5/2028.75；只计一个150节点|\n|Sagulung|150MW，AMDAL咨询C，日历D|2031.5/2030.25/2029.5；不把90MW租赁叠加|\n|WNTS→Pemping→Mako|管道先进施工B、实际通气未知；Mako首气Q42027目标|管道Sep/Oct2026目标与新气分开；机组可用燃气2029/2028/2027.75为条件日期|\n|Nongsa/Kabil SWRO|400+350L/s产品工作口径，数量B/C、净交付D|2029.75/2028.75/2027.75；DC份额50/75/90%×交付80/90/95%；替代桥接水，不相加|\n|Kabil过渡水|5.2MLD自有设施+2.0BP是全园区，不是DC余量|只对5.2假设0/25/50%给DC×交付80/90/95%=0/1.17/2.47MLD；BP2.0未额外计入|\n'
    text+='\n**燃气新更新：**9月17日发行人RNS正文重申Mako首气Q42027，WNTS–Pemping调试预计9–10月且以ORF与调试气为条件。90%是资本合同覆盖，不是90%工程进度；页面AI摘要未采用。[发行人RNS全文镜像](https://www.investegate.co.uk/announcement/rns/empyrean-energy--eme/operational-update/9777243)，[交易所同一公告记录](https://www.londonstockexchange.com/news-article/market-news/operational-update/17791956)。同一公告多个托管页只算一个证据家族。\n\n'
    text+='园区供电的MVA合同是用户上限，不是发电净增：NDP1064MVA作为父级嵌套上限；Altiva2×345不另加到NDP父级；Neutra90MVA按2025–28分期事实，再用30/60/90分析tranches；DayOne511MVA用150/300/511分析tranches，PF0.88；NDP/NeutraPF0.9、AltivaPF0.95。BW120MVA维持旧参考，400MVA option未启用。所有分析tranche和日期在connection_tranches.csv，不能引用为公开披露的真实分期。[PLN DayOne合同复核](https://www.plnbatam.com/pln-batam-dan-dayone-wujudkan-data-center-terbesar-di-indonesia-perkuat-kota-batam-sebagai-destinasi-utama-investasi-industri-digital/)。\n\n'
    text+='租赁90/50/30未取得原机退出对照，太阳能100MWac未取得储能/持续夜间firm保证，跨海互联2028/2031版本未取得一致净交付数据；主路径净新增记账为0是采用规则，实际增量仍未知。Kabil700/全园区1200是竞争规模，不和750累计，700替代350另测。\n\n'
    text+='## 从电水预算到IT\n\n共有系统其他负荷基准=761−128.001≈632.999MW。128.001是October当前Batam库存按参考LF/PUE和1.2峰值系数推算的DC负荷，非March实测；向March迁移是分析假设，另用75%迁移敏感性检查时间错配。剩余项包括全部Bintan及其他未入库负荷；自2026.25近似March锚点按2/3/4%年增长。这样保持供需地理口径一致，不把未来含DC的总峰值再次当非DC负荷扣除，但不宣称获得单岛实测余量。\n\n'
    text+='净DC电力预算 = [880.8×既有留存 + Σ(额定新增×有效外售份额×可用率)]/(1+备用率) − 其他系统负荷。该预算是设施电MW，不是IT MW。对每条phase按成熟期LF×PUE×1.2预留电力，厂外SWRO电另预留；園区合同按PUE×IT预留。直接水MLD=IT MW×LF×WUE L/kWh×0.024×峰值系数1.25。产品L/s×0.0864=MLD，产品水不再乘RO回收率。\n\n'
    text+='参考稳态LF按原profile为0.60/0.65/0.75，投运后第一/第二年按原年龄曲线爬坡；PUE/WUE沿用项目或类比代理，均不冒充运行表计。稳定预留取未来至2031前最低预算，保护已准入负荷；先按原计划日再phase_id分配，同一phase可部分投运，实际顺序未知。2026已投运库存始终保留，若备用/其他负荷使不足则分列service/curtailment，不能从waiting中隐去。\n\n'
    text+='## 最影响结论的假设\n\n主区间固定运行参数；下列逐项变化均只改变一个假设，不能相加，也不代表概率。\n\n|敏感性|2030条件投运相对参考变化（MW IT）|\n|---|---:|\n'
    for r in tab['sensitivity'][:10]:text+=f'|{r["family"]} / {r["scenario"]}|{r["delta2030_commissioned_IT_MW"]:+.1f}|\n'
    text+='\n运行参数单独检查：\n\n|变化|2030条件投运|2030直接水年均MLD|2030设施电GWh/年|\n|---|---:|---:|---:|\n'
    for r in tab['scenario_metrics']:
        if r['family']=='运行参数':text+=f'|{r["scenario"]}|{r["commissioned2030_IT_MW"]:.1f}|{r["water2030_MLD"]:.2f}|{r["facility2030_GWh"]:.0f}|\n'
    text+='\n主路径年末负荷参考与范围：\n\n|年|设施电GWh/年范围（参考）|直接水年均MLD范围（参考）|年末服务削减MW IT范围（参考）|\n|---|---:|---:|---:|\n'
    for r in env:text+=f'|{r["year"]}|{r["facility_electricity_GWh_lower"]:.0f}–{r["facility_electricity_GWh_upper"]:.0f}（{r["facility_electricity_GWh_reference"]:.0f}）|{r["annual_mean_water_MLD_lower"]:.2f}–{r["annual_mean_water_MLD_upper"]:.2f}（{r["annual_mean_water_MLD_reference"]:.2f}）|{r["curtailed_end_IT_MW_lower"]:.1f}–{r["curtailed_end_IT_MW_upper"]:.1f}（{r["curtailed_end_IT_MW_reference"]:.1f}）|\n'
    text+='\n水限制释放上限见power_relaxation.csv：固定共同路径年末已准入的每条phase，用线性规划最大化剩余额外IT，同时保留所有电力合同、区域预算和SWRO厂外电预留；它必然不低于joint，是当期可增容量上限，不是额外项目真实RFS。完整重跑power_only FIFO路径另保留在情景结果，它可能因优先项目耗电不同而略低于joint，二者差值不用于因果归因。2026存量若高于模型未来预留预算，不新增准入并分列服务削减。\n\n'
    text+='## 每个IT phase怎么读\n\nExcel列40条phase×5年=200条分期范围，120条三路径首批/全批条件准入日期，全部年度项目结果与各约束用量；phase_range.csv同样可直接筛选。主范围采用三供给路径的先到先入；priority_expanded列另外用三路径×正/反顺位六个组合，表示未知分配顺序对各项目的影响。**不同phase的界不能相加**，区域年度范围直接从整条路径计算。未完整准入的全批日期记null并标记2030后右删失，不编造未来完工年份。\n\n下表分期范围采用包含顺位的六组合；原生设计容量和原参考实现比例后的计划容量并列，部分24MW阶段原模型只采用14.4MW，不当作本轮资源缺口。参考列保持先到先入，不能当成运营商优先级或建设承诺。某phase参考0是该排队规则的分配结果，不证明它不能投运。\n\n|项目/分期|原计划COD|原生/参考计划MW IT|2030准入范围（含顺位）|参考准入|\n|---|---:|---:|---:|---:|\n'
    for r in tab['phase_range']:
        if r['year']==2030 and r['capacity_role']=='addition' and r['project_id'] in ['BPP003','BPP004','BPP005','BPP006','BPP007','BPP008']:
            text+=f'|{r["project_name"]} / {r["phase_id"]}|{r["native_planned_COD"]:.3f}|{r["native_IT_MW"]:.1f}/{r["planned_IT_MW"]:.1f}|{r["priority_expanded_commissioned_end_IT_MW_lower"]:.1f}–{r["priority_expanded_commissioned_end_IT_MW_upper"]:.1f}|{r["commissioned_end_IT_MW_reference"]:.1f}|\n'
    strong=next(r for r in tab['scenario_metrics'] if r['scenario']=='strong_projects_only')
    text+=f'\n如果只接受施工/EPC证据较强的120MW电厂，Tanjung外售与两个150MW节点均不兑现，则2030条件投运仅约{strong["commissioned2030_IT_MW"]:.1f}MW IT（参考负荷与备用政策下）。它是证据保守压力测试；说明参考约400MW仍实质依赖外售和后续150MW工程，并非都已签约落地。\n\n'
    text+='GDC Batam/Quantum等共享园区外项目没有可量化逐户水/线路资料，沿用局部供给足额代理并接受区域电力约束；这使其估计偏向充足，不证明其现场管线具备条件。Nongsa1.8786MLD是支撑已披露存量的模型水底座，并非实测余量；不扩展到新项目，SWRO之前因此仍可能出现水限制。主区间已包括零Tanjung外售下行，既有供给下降、零新燃气、更高LF/WUE、另类SWRO与排队顺序为独立压力测试。\n\n'
    text+='## 可复核文件\n\n报告HTML、PDF曲线、Excel和同名PNG在本目录；数据在../data/batam_resource_closure_20261008。sources/observations/gap_disposition/assumptions分别保存来源、事实、闭合状态和假设。所有搜索原始返回、HTTP失败和归档在raw；PLN2025年报只取得需申请的入口，未发送消息或声称读过全文。重建：项目根运行python src/build_batam_resource_closure_20261008.py；验证python src/check_batam_resource_closure_20261008.py。\n\n'
    text+='D192是Batam专项的最新条件范围；全三地D189入口、既有IT曲线和旧PDF/Excel保持原样。自动检查确认模型守恒、上限、旧参考重现及旧文件哈希，不能替代工程验收。\n'
    (O/(NAME+'.md')).write_text(text);(O/(NAME+'.html')).write_text(render_md(text))
    wb=Workbook();wb.remove(wb.active)
    sheets=[('00_读法',[dict(readme='D192 Batam40叶分期，2026–2030；主范围三供给路径固定LF/PUE/WUE；不是CI；分期界不可相加；实际交付未全验证')]),('01_年度范围',env),('02_年度供给',[r for r in tab['annual_supply'] if r['scenario'] in CORE]),('03_分期范围',tab['phase_range']),('04_分期准入',tab['phase_opening']),('05_假设强度',tab['assumptions']),('06_项目参考',[r for r in tab['annual_project'] if r['scenario']=='reference']),('07_电源分期',[r for r in tab['generation_assets'] if r['scenario'] in CORE]),('08_连接分期',tab['connection_tranches']),('09_事实更新',tab['observations']),('10_闭合状态',tab['gap_disposition']),('11_来源',tab['sources']),('12_情景结果',tab['scenario_metrics']),('13_敏感性',tab['sensitivity']),('14_情景参数',tab['scenario_parameters']),('15_分期参数',tab['phase_parameters']),('16_约束参考',[{k:v for k,v in r.items() if k!='coefficients'} for r in tab['constraint_usage'] if r['scenario']=='reference']),('17_准入批次参考',[r for r in tab['commissioning_cohorts'] if r['scenario']=='reference'])]
    sheets.append(('18_水约束释放上限',tab['power_relaxation']))
    for title,rows in sheets:
        ws=wb.create_sheet(title);keys=list(dict.fromkeys(k for r in rows for k in r));ws.append(keys)
        for r in rows:
            values=[]
            for k in keys:
                v=r.get(k);v=json.dumps(v,ensure_ascii=False) if isinstance(v,(dict,list)) else v
                if isinstance(v,str) and v[:1] in '=+-@':v="'"+v
                values.append(v)
            ws.append(values)
        ws.freeze_panes='C2';ws.auto_filter.ref=ws.dimensions
        for c in ws[1]:c.font=Font(bold=True,color='FFFFFF');c.fill=PatternFill('solid',fgColor='264653');c.alignment=Alignment(wrap_text=True)
        for i,k in enumerate(keys,1):ws.column_dimensions[ws.cell(1,i).column_letter].width=48 if any(q in k.lower() for q in ['boundary','finding','assumption','disposition','url']) else 25
        for row in ws.iter_rows(min_row=2):
            for c in row:
                c.alignment=Alignment(wrap_text=True,vertical='top')
                if isinstance(c.value,(int,float)):c.number_format='0.000'
    wb.save(O/(NAME+'.xlsx'))
    fig,axs=plt.subplots(2,2,figsize=(13,9));years=np.array([r['year'] for r in env])
    for ax,field,label in [(axs[0,0],'commissioned_end_IT_MW','Conditional commissioned IT (MW)'),(axs[0,1],'waiting_end_IT_MW','Waiting IT (MW)')]:
        ax.fill_between(years,[r[field+'_lower'] for r in env],[r[field+'_upper'] for r in env],color='#7db5ad',alpha=.35,label='Core supply-path envelope')
        ax.plot(years,[r[field+'_reference'] for r in env],'-o',color='#12665a',label='Joint reference')
        ax.plot(years,[r['power_only_'+field] for r in env],'--',color='#db8c35',label='Water-relaxed paired ceiling' if field.startswith('commissioned') else 'Water-relaxed paired waiting floor')
        if field.startswith('commissioned'):ax.plot(years,[r['planned_IT_MW'] for r in env],':',color='#6d6d6d',label='Native planned IT')
        ax.set_ylabel(label);ax.legend(fontsize=8)
    for key,title,ax in [('shared_available_supply_MW','Shared available supply (MW electric)',axs[1,0]),('DC_power_budget_MW','Net DC power budget (MW electric)',axs[1,1])]:
        for case,color in zip(CORE,['#a84942','#12665a','#4d75a5']):
            rows=[r for r in tab['annual_supply'] if r['scenario']==case];ax.plot(years,[r[key] for r in rows],'-o',label=case,color=color)
        ax.set_ylabel(title);ax.legend(fontsize=8)
    for ax in axs.flat:ax.set_xticks(years);ax.grid(alpha=.2);ax.set_xlabel('Year end')
    fig.suptitle('Batam phased utility delivery estimates | 2026-2030\nFixed native IT phases; reference LF/PUE/WUE; conditional engineering envelope, not confidence interval',fontsize=13)
    fig.text(.5,.012,'Shared supply includes Batam-Bintan; other-system loads include Bintan. March2026 anchor; future values are assumptions.',ha='center',fontsize=9)
    fig.tight_layout(rect=[0,.03,1,.93]);fig.savefig(O/(NAME+'.png'),dpi=180);fig.savefig(O/(NAME+'.pdf'));plt.close(fig)

if __name__=='__main__':run()
