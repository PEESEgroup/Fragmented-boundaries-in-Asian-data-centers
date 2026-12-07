"""D187 annual demand, fixed-asset phase constraints, sensitivity and delivery."""
from pathlib import Path
from collections import defaultdict
import csv,json,hashlib,math,copy,html,zipfile
import numpy as np
from scipy.optimize import linprog
from openpyxl import Workbook
from openpyxl.styles import Font,PatternFill,Alignment
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'data/water_energy_integrated_v1';OUT=ROOT/'outputs/water_energy_integrated_v1'
YEARS=range(2026,2031);REGIONS=['SG','JOHOR','BATAM']
TYPES=['municipal_fresh','direct_surface_fresh','reclaimed','desalinated','rainwater']
MODE={'low':0,'reference':1,'high':2}
def read(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def num(x,default=0.):
    try:return float(x) if math.isfinite(float(x)) else default
    except (TypeError,ValueError):return default
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
def write(name,rows):
    keys=list(dict.fromkeys(k for r in rows for k in r)) or ['status']
    with (DATA/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=keys);w.writeheader()
        for r in rows:w.writerow({k:json.dumps(v,ensure_ascii=False) if isinstance(v,(dict,list)) else v for k,v in r.items()})
def amount(p,t):
    return p['native_IT_MW'] if p['capacity_role']=='baseline' else (p['native_IT_MW']*p['native_reference_fraction'] if t>=p['COD'] else 0.)
def coefficients(p,t,s,config):
    i=MODE[s['lf_mode']];j=MODE[s['pue_mode']];k=MODE[s['wue_mode']]
    age=100. if p['capacity_role']=='baseline' else max(0.,t-p['COD'])
    profile=config['ramps'][p['ramp_profile']]
    row=profile[2 if age>=2 else 1 if age>=1 else 0]
    lf=row[2+i] if s['constant_lf'] is None else s['constant_lf']
    pu=p['PUE'][j];wu=p['WUE'][k]
    if s['startup_pue'] and p['capacity_role']!='baseline':pu+=.1 if age<1 else .05 if age<2 else 0.
    if s['tech_switch'] and p['shared_system'] and p['capacity_role']!='baseline':
        wu=min(wu,s['tech_wue']);pu+=s['tech_pue_penalty']
    return lf,pu,wu
def water_mix(p,t,s):
    mix={k:0. for k in TYPES};pid=p['project_id']
    if p['region']=='SG':mix['reclaimed']=p['reclaimed_reference_fraction'];mix['municipal_fresh']=1-mix['reclaimed']
    elif p['region']=='JOHOR':
        if pid=='JHP006':mix['direct_surface_fresh']=.4;mix['municipal_fresh']=.6
        elif pid in ['JHP003','JHP004'] and t>=2028+s['water_shift']:mix['reclaimed']=1.
        else:mix['reclaimed']=p['reclaimed_reference_fraction'];mix['municipal_fresh']=1-mix['reclaimed']
    elif pid in ['BPP001','BPP002','BPP003','BPP004','BPP005','BPP006','BPP007','BPP008','BPP009'] and t>=2028+s['water_shift']:
        mix['desalinated']=1. if s.get('rain_shortfall') else .95;mix['rainwater']=1-mix['desalinated']
    elif pid=='BPP006':mix['rainwater']=.1;mix['municipal_fresh']=.9
    else:mix['municipal_fresh']=1.
    return mix
def points(year,phases,s,extra=()):
    values=[float(year),float(year+1),2028+s['water_shift']]+list(extra)
    for p in phases:
        if p['capacity_role']=='addition':values.extend([p['COD'],p['COD']+1,p['COD']+2])
    return sorted(set(v for v in values if year<=v<=year+1))
def make_parameters(phases,config):
    old={r['phase_id']:r for r in read(ROOT/'data/water_energy_regional_v1/phase_parameters.csv')}
    members={pid:s['system_id'] for s in config['systems'] for pid in s['project_ids']}
    source_map={r['source_key']:r for r in config['sources']};pp=[];projectrows=[];adoption=[];ramps=[]
    bypid=defaultdict(list)
    for raw in phases:
        pid=raw['project_id'];q=copy.deepcopy(config['projects'][pid]);q.update(config['phase_overrides'].get(raw['phase_id'],{}));o=old[raw['phase_id']]
        refs=list(dict.fromkeys(q['sources']+config['projects'][pid]['sources']+o['sources'].split(';')))
        if raw['region']=='BATAM' and pid in members:refs+=['integrated:BAT_ROUTE']
        q.update(region=raw['region'],project_id=pid,phase_id=raw['phase_id'],project_name=raw['project_name'],phase_name=raw['phase_name'],
            capacity_role=raw['capacity_role'],native_IT_MW=num(raw['IT_capacity_MW']),native_reference_fraction=num(raw['reference_realization_fraction'],1),
            COD=num(raw['selected_time_numeric'],9999),shared_system=members.get(pid,''),working_stage=raw['working_stage'],
            reclaimed_reference_fraction=num(o['reclaimed_reference_fraction']),original_address=raw['address'],
            working_location=o['working_location'],location_precision=raw['location_review_precision'] or raw['coordinate_precision'] or 'region/park proxy',
            supply_chain_working=('August2026BP: NDP mainlyDuriangkang;Nongsa supplemental. Octoberdenial conflicts; datedchainworkingproxy; SWROfuture separate' if raw['region']=='BATAM' and pid in members and pid not in ['BPP003','BPP006'] else o['supply_chain_working']),
            sources=list(dict.fromkeys(refs)),source_urls='\n'.join(dict.fromkeys(source_map[k]['url'] for k in refs if source_map[k].get('url'))),
            range_status='analytical_envelope_not_confidence_interval',baseline_age='stable_bin_proxy_not_known_actual_age',
            LF_age_boundary='native planned availability; resource-blocked actual opening not endogenous',
            water_boundary='onsite direct-water workingproxy; withdrawal/consumption boundaries not all harmonized')
        pp.append(q);bypid[pid].append(q)
    for pid,rows in bypid.items():
        p=rows[0];q=config['projects'][pid];rr=config['ramps'][q['ramp_profile']]
        row=dict(project_id=pid,region=p['region'],project_name=p['project_name'],phase_rows=len(rows),
            full_design_IT_MW=sum(x['native_IT_MW'] for x in rows),baseline_IT_MW=sum(x['native_IT_MW'] for x in rows if x['capacity_role']=='baseline'),
            reference2030_IT_MW=sum(amount(x,2031-1e-8) for x in rows),adoption_layer=q['adoption_layer'],
            shared_system=p['shared_system'],ramp_profile=q['ramp_profile'],IT_cooling=q['IT_cooling'],outdoor_heat_rejection=q['outdoor_heat_rejection'],
            PUE_basis=q['PUE_basis'],WUE_basis=q['WUE_basis'],pair_status=q['pair_status'],applicability=q['applicability'],
            phase_exception='BPH002-P1 usesfirstphaseaircooledWUE0.20;20MWexpansionprojectWUE0.89' if pid=='BPP002' else '',
            source_keys=';'.join(p['sources']),source_urls=p['source_urls'],location=p['working_location'],location_precision=p['location_precision'],
            evidence_boundary='working parameters; fullscope macro coverage doesnot mean fullsite meter/utility verification')
        metrics=[('PUE',q['PUE'],q['PUE_basis'],'facility/IT electricity'),('WUE',q['WUE'],q['WUE_basis'],'L/kWh IT'),
            ('LF_first12m',[rr[0][2],rr[0][3],rr[0][4]],q['LF_basis'],'IT average/nameplate'),
            ('LF_stable',[rr[2][2],rr[2][3],rr[2][4]],q['LF_basis'],'IT average/nameplate'),
            ('rack_density_kW',q['rack_density_kW'],q['rack_density_basis'],'kW/rack; noITrevision')]
        for metric,vals,basis,unit in metrics:
            for mode,val in zip(['low','reference','high'],vals):row[metric+'_'+mode]=val
            adoption.append(dict(project_id=pid,region=p['region'],metric=metric,low=vals[0],reference=vals[1],high=vals[2],unit=unit,
                basis=basis,applicability=q['applicability'],phase_exception=row['phase_exception'],source_keys=row['source_keys'],source_urls=p['source_urls']))
        projectrows.append(row)
        for r in rr:ramps.append(dict(project_id=pid,profile=q['ramp_profile'],start_month=r[0],end_month=r[1],LF_low=r[2],LF_reference=r[3],LF_high=r[4],
            basis=q['LF_basis'],boundary='baselineuses24+bin;eachadditionstartsownclock;nativeplannedavailability;notbilledoccupancy',source_keys=';'.join(q['LF_sources'])))
    return pp,projectrows,adoption,ramps

SUMCOLS=['end_year_IT_MW','annual_equivalent_IT_MW','annual_mean_IT_load_MW','annual_mean_grid_load_MW',
    'facility_electricity_GWh','IT_electricity_GWh','direct_water_ML','annual_mean_water_MLD',
    'end_year_rated_grid_requirement_MW','end_year_average_IT_load_MW','end_year_average_grid_load_MW',
    'end_year_average_water_MLD','end_year_planning_peak_water_MLD']+[k+'_ML' for k in TYPES]
def aggregate(rows,keys):
    groups={}
    for r in rows:
        key=tuple(r[k] for k in keys)
        if key not in groups:groups[key]={**dict(zip(keys,key)),**{f:0. for f in SUMCOLS},'leaf_rows':0}
        for f in SUMCOLS:groups[key][f]+=r[f]
        groups[key]['leaf_rows']+=1
    return list(groups.values())
def annual_account(phases,config,scenario,detail=True):
    rows=[];s=scenario
    for p in phases:
        for year in YEARS:
            e=it=w=equiv=0.;quant={k:0. for k in TYPES}
            for a,b in zip((pt:=points(year,[p],s)),pt[1:]):
                t=(a+b)/2;cap=amount(p,t);lf,pu,wu=coefficients(p,t,s,config);dt=b-a
                equiv+=cap*dt;it+=cap*lf*8.76*dt;e+=cap*lf*pu*8.76*dt
                v=cap*lf*wu*8.76*dt;w+=v
                for k,share in water_mix(p,t,s).items():quant[k]+=v*share
            end=amount(p,year+1-1e-8);lf,pu,wu=coefficients(p,year+1-1e-8,s,config)
            r=dict(region=p['region'],project_id=p['project_id'],phase_id=p['phase_id'],year=year,scenario=s['scenario'],
                end_year_IT_MW=end,annual_equivalent_IT_MW=equiv,annual_mean_IT_load_MW=it/8.76,
                annual_mean_grid_load_MW=e/8.76,facility_electricity_GWh=e,IT_electricity_GWh=it,direct_water_ML=w,annual_mean_water_MLD=w/365,
                end_year_rated_grid_requirement_MW=end*pu,end_year_average_IT_load_MW=end*lf,end_year_average_grid_load_MW=end*lf*pu,
                end_year_average_water_MLD=end*lf*24*wu/1000,end_year_planning_peak_water_MLD=end*lf*24*wu/1000*s['water_peak'],
                end_year_LF=lf,end_year_PUE=pu,end_year_WUE=wu,
                source_keys=';'.join(p['sources']) if detail else '',
                temporal_boundary='2026cutoffstockfull-year-equivalent;plannednewCODage,notcalendaractuals')
            r.update({k+'_ML':v for k,v in quant.items()});rows.append(r)
    return rows,aggregate(rows,['region','year','scenario']),aggregate(rows,['region','project_id','year','scenario'])

def prepare_assets(phases,config):
    assets=read(ROOT/'data/water_energy_regional_v1/shared_assets.csv');ref=config['scenarios'][0]
    bypid=defaultdict(list)
    for p in phases:bypid[p['project_id']].append(p)
    def baseneed(ids,res):
        return sum(p['native_IT_MW']*(coefficients(p,2026.,ref,config)[1] if res=='power' else coefficients(p,2026.,ref,config)[0]*coefficients(p,2026.,ref,config)[2]*24/1000*ref['water_peak'])
            for pid in ids for p in bypid[pid] if p['capacity_role']=='baseline')
    for a in assets:
        a['quantity']=num(a['quantity']);a['reference_COD']=num(a['reference_COD']);a['D185_quantity']=a['quantity']
        if a['asset_id'] in ['KULAI_BASE','AT_TEMP','NONGSA_TEMP','KABIL_TEMP']:
            a['quantity']=baseneed(a['member_project_ids'].split(';'),'water')
            a['evidence_class']='explicitexistingstockadequacyassumption;D187referenceonly;fixedacrosssensitivity'
        if a['asset_id'].startswith('GRID_'):
            baseline_power=baseneed(a['member_project_ids'].split(';'),'power')
            if baseline_power>a['quantity']:
                a['quantity']=baseline_power
                a['evidence_class']='unquantifiedgridadequacyproxy;newreferencebaselinefloorupdatedonce;notpublicpowerquantity'
                a['allocation_formula']='max(D185fullcampusadequacyproxy,D187referencebaselineIT*PUE);frozenafterupdate'
        a['fixed_capacity_boundary']='D185physicalworkingvaluesfrozen;baselineadequacyproxiesrefreshedonce;noautomaticresizingwithdemand'
    # Record baseline power assumptions independently; do not resize at sensitivity endpoints.
    for system in config['systems']:
        for pid in system['project_ids']:
            assets.append(dict(system_id=system['system_id'],asset_id='BASE_POWER_'+pid,name='Existing baseline power adequacy proxy',resource='power',member_project_ids=pid,
                quantity=baseneed([pid],'power'),unit='MW assumption',reference_COD=2026.,evidence_class='explicitexistingstockadequacyassumption;fixed',
                parent_asset_id='',allocation_formula='D187baselineIT*referencePUE;notnewcontract',source_keys='integrated:METHOD',D185_quantity='',fixed_capacity_boundary='fixedbaselineproxy'))
    return assets

def shared_constraints(phases,assets,config,s,detail=True):
    amap={a['asset_id']:a for a in assets};annual=[];usages=[];alloc=[];intervals=[]
    def qty(key):return amap[key]['quantity']
    def active(key,t):
        a=amap[key];shift=s['water_shift'] if a['resource']=='water' else s['power_shift']
        return t>=a['reference_COD']+(shift if a['reference_COD']>2026 else 0.)
    for system in config['systems']:
        sid=system['system_id'];pidlist=system['project_ids'];ps=[p for p in phases if p['project_id'] in pidlist]
        n=len(ps);baseline=np.array([p['capacity_role']=='baseline' for p in ps]);ids=[p['project_id'] for p in ps]
        sysassets=[a for a in assets if a['system_id']==sid];dates=[a['reference_COD']+(s['water_shift'] if a['resource']=='water' else s['power_shift']) for a in sysassets if a['reference_COD']>2026]
        for year in YEARS:
            acc=defaultdict(float);perpid=defaultdict(lambda:defaultdict(float));binding=set();last=None
            pt=points(year,ps,s,dates)
            for a,b in zip(pt,pt[1:]):
                t=(a+b)/2;dt=b-a;demand=np.array([amount(p,t) for p in ps]);coeff=[coefficients(p,t,s,config) for p in ps]
                power=np.array([c[1] for c in coeff]);lf=np.array([c[0] for c in coeff]);water=np.array([c[0]*c[2]*24/1000*s['water_peak'] for c in coeff]);cc=[]
                def add(key,res,members,cap,factor=1.,basis=''):
                    co=(power if res=='power' else water)*np.array([pid in members for pid in ids])*factor
                    c=dict(key=key,res=res,co=co,cap=cap,dedicated=cap,basis=basis)
                    if res=='water' and s['fresh_backup']:c['cap']=max(cap,float(co@demand))
                    cc.append(c)
                def grid(pid):
                    base=qty('BASE_POWER_'+pid);add('GRID_'+pid,'power',[pid],qty('GRID_'+pid) if active('GRID_'+pid,t) else base,basis='unverifiedfullcampusproxyfrozenatD185')
                if sid=='KULAI_SEDENAK':
                    cap=qty('KULAI_BASE')+(qty('SEM50')*s['sem_share']*s['network_delivery']*(1-s['drought']) if active('SEM50',t) else 0.)
                    if s['sem3'] and active('SEM3_OPTION',t):cap+=qty('SEM3_OPTION')*.1*s['network_delivery']*(1-s['drought'])
                    add('SEM50_POOL','water',pidlist,cap,basis='regionalcandidatepool;DCshareassumed')
                    add('WEST31_ROUTE','water',['JHP045'],qty('WEST31')*s['network_delivery']*(1-s['drought']) if active('WEST31',t) else 0.,basis='serialdownstreamnotadditive')
                    add('WEST_POWER','power',['JHP045'],qty('WEST_POWER') if active('WEST_POWER',t) else 0.,basis='N-1deviceenvelopenotfirmgridallocation')
                    add('YTL_POWER','power',['JHP009'],qty('YTL_POWER_OLD')+(qty('YTL_POWER_UPGRADE') if active('YTL_POWER_UPGRADE',t) else 0.),basis='300publichistorical+inferredupgrade')
                    for pid in pidlist:
                        if pid not in ['JHP009','JHP045']:grid(pid)
                elif sid=='JOHOR_REUSE':
                    recovery=s['reuse_recovery'];der=1-s['reclaimed_derating']
                    add('MY07_WATER','water',['JHP008'],4*recovery*der,basis='4feed*recovery')
                    add('COMP_WATER','water',['JHP034'],4*recovery*der,basis='4processinginterfaceconservativefeedinterpretation')
                    add('IWK12_PARENT','water',['JHP008','JHP034'],12*recovery*der,basis='sharedparentfeed;remaining4unassigned')
                    add('AT_WPP','water',['JHP003','JHP004'],qty('AT_WPP')*der if active('AT_WPP',t) else qty('AT_TEMP'),basis='fixedD185threshold;actualsizeunknown;independentIWKfeed')
                    add('MY07_POWER','power',['JHP008'],qty('MY07_POWER'),basis='400MWESA')
                    for pid in ['JHP034','JHP003','JHP004']:grid(pid)
                else:
                    ng=[pid for pid in pidlist if pid not in ['BPP003','BPP006']];kb=['BPP003','BPP006']
                    rec=s['swro_recovery'] if s['water_delivery_basis']=='feed' else 1.
                    for key,temp,members in [('NONGSA_SWRO','NONGSA_TEMP',ng),('KABIL_SWRO','KABIL_TEMP',kb)]:
                        enabled=active(key,t);cap=qty(key)*s['swro_share']*s['network_delivery']*rec*(1-s['swro_derating']) if enabled else qty(temp)
                        factor=(1. if s.get('rain_shortfall') else .95) if enabled else 1.
                        # Existing alternative supply retained only if greater; not added to newSWRO.
                        cap=max(qty(temp)*factor,cap) if enabled else cap
                        add(key,'water',members,cap,factor,basis='independentgeographicpool;95%SWRO/5%unverifiedrain')
                    cap=qty('NDP_POWER') if active('NDP_POWER',t) else sum(qty('BASE_POWER_'+pid) for pid in ng)
                    if s['ndp_nonoverlap'] and active('NDP_POWER',t):cap+=qty('ALTIVA_POWER')
                    add('NDP_POWER','power',ng,cap,basis='contractceilingnotgeneration;tenantnested')
                    alt=qty('ALTIVA_POWER')*(.5 if s['redundant_feeds'] else 1.)
                    add('ALTIVA_POWER','power',['BPP008'],alt if active('ALTIVA_POWER',t) else 0.)
                    bw=qty('BW_POWER')*(.5 if s['redundant_feeds'] else 1.)+(qty('BW_OPTION') if s['bw_option'] and active('BW_OPTION',t) else 0.)
                    add('BW_POWER','power',['BPP005'],bw)
                    add('KABIL_POWER','power',['BPP006'],qty('KABIL_POWER') if active('KABIL_POWER',t) else 0.)
                    add('NEUTRA_POWER','power',['BPP003'],qty('NEUTRA_POWER') if active('NEUTRA_POWER',t) else 0.)
                A=np.array([c['co'] for c in cc]);caps=np.array([c['cap'] for c in cc]);lower=np.where(baseline,demand,0.)
                result=linprog(-np.ones(n),A_ub=A,b_ub=caps,bounds=list(zip(lower,demand)),method='highs')
                stressed_baseline=False
                if not result.success:
                    # Exact lexicographic objective, avoiding invented supply to save existing stock.
                    z=linprog(-baseline.astype(float),A_ub=A,b_ub=caps,bounds=list(zip(np.zeros(n),demand)),method='highs')
                    if not z.success:raise ValueError(z.message)
                    result=linprog(-np.ones(n),A_ub=A,b_ub=caps,A_eq=[baseline.astype(float)],b_eq=[float(baseline@z.x)],bounds=list(zip(np.zeros(n),demand)),method='highs')
                    stressed_baseline=True
                if not result.success:raise ValueError((sid,s['scenario'],t,result.message))
                served=np.minimum(demand,np.maximum(0,result.x));dd=float(demand.sum());ss=float(served.sum());bd=float((demand-served)[baseline].sum())
                for c in cc:
                    needed=float(c['co']@demand);used=float(c['co']@served);lim=needed>c['cap']+1e-7
                    if lim:binding.add(c['key'])
                    if detail:usages.append(dict(system_id=sid,scenario=s['scenario'],year=year,interval_start=a,interval_end=b,constraint_id=c['key'],resource=c['res'],
                        available=c['cap'],dedicated_available=c['dedicated'],unconstrained_requirement=needed,used=used,slack=c['cap']-used,
                        shortfall=max(0,needed-c['cap']),unit='MW ratedelectrical' if c['res']=='power' else 'MLD planningpeak',
                        source_boundary=c['basis'],baseline_stressed=stressed_baseline,
                        phase_coefficients={p['phase_id']:float(c['co'][i]) for i,p in enumerate(ps) if c['co'][i]}))
                acc['requested']+=dd*dt;acc['served']+=ss*dt;acc['baseline_deficit']+=bd*dt
                acc['energy']+=float((served*power*lf).sum())*8.76*dt
                acc['water']+=float((served*water).sum())/s['water_peak']*365*dt
                # Backup once per disjoint route: parent/child serial constraints are not additive.
                extra={c['key']:max(0,float(c['co']@served)-c['dedicated']) for c in cc if c['res']=='water'}
                backup=max(extra.values(),default=0.) if sid=='KULAI_SEDENAK' else sum(v for k,v in extra.items() if k!='IWK12_PARENT')
                if not s['fresh_backup']:backup=0.
                acc['backup']+=backup/s['water_peak']*365*dt
                if detail:
                    intervals.append(dict(system_id=sid,scenario=s['scenario'],year=year,interval_start=a,interval_end=b,requested_IT_MW=dd,serviceable_IT_MW=ss,
                        deferred_IT_MW=dd-ss,baseline_deferred_IT_MW=bd,objective='protectbaselinewherefeasible;lexicographicbaselinefirstotherwise;thenmaxIT'))
                    for i,p in enumerate(ps):
                        z=perpid[p['project_id']];z['requested']+=demand[i]*dt;z['served']+=served[i]*dt;z['baseline_deferred']+=(demand[i]-served[i])*baseline[i]*dt
                        alloc.append(dict(system_id=sid,scenario=s['scenario'],year=year,interval_start=a,interval_end=b,project_id=p['project_id'],phase_id=p['phase_id'],
                            requested_IT_MW=float(demand[i]),serviceable_IT_MW=float(served[i]),deferred_IT_MW=float(demand[i]-served[i]),
                            LF=float(lf[i]),PUE=float(power[i]),WUE=coeff[i][2],scope='conditionalLPallocationnotcustomerpriorityoractualopening'))
                last=(dd,ss,bd)
            dd,ss,bd=last
            annual.append(dict(system_id=sid,scenario=s['scenario'],year=year,end_year_requested_IT_MW=dd,end_year_serviceable_IT_MW=ss,
                end_year_deferred_IT_MW=max(0,dd-ss),end_year_baseline_deferred_IT_MW=bd,
                annual_equivalent_requested_IT_MW=acc['requested'],annual_equivalent_serviceable_IT_MW=acc['served'],
                annual_service_deficit_MW_year=max(0,acc['requested']-acc['served']),baseline_service_deficit_MW_year=acc['baseline_deficit'],
                conditional_electricity_GWh=acc['energy'],conditional_direct_water_ML=acc['water'],fresh_backup_ML=acc['backup'],
                limiting_constraints=';'.join(sorted(binding)),boundary='3systems66leavesonly;conditionalupperbound;resourcewaitingnotactualoutageorresourceefficiencysaving'))
    return annual,usages,alloc,intervals

def ancillary(regional,projects,config,phases):
    context=[];aux=[];cost=[];sat=[];ref=[r for r in regional if r['scenario']=='reference']
    baseline={reg:next(r for r in ref if r['region']==reg and r['year']==2026) for reg in REGIONS}
    for r in ref:
        reg=r['region'];year=r['year'];fresh=r['municipal_fresh_ML']/365
        b=baseline[reg]
        if reg=='SG':
            context.append(dict(region=reg,year=year,metric='direct_water_context',modeled=r['annual_mean_water_MLD'],benchmark=440*4.54609,unit='MLD',
                ratio=r['annual_mean_water_MLD']/(440*4.54609),benchmark_scope='PUBtotalcurrentdemandnotcapacity;DCdirectsourceboundariesapproximate',source_keys='integrated:PUB_DEMAND'))
            context.append(dict(region=reg,year=year,metric='electricity_context',modeled=r['facility_electricity_GWh']/1000,benchmark=58.,unit='TWh',ratio=r['facility_electricity_GWh']/58000,
                benchmark_scope='2024nationalconsumptionhistorical;includesexistingDC;notcapacityorcitywiderealizedshare',source_keys='integrated:EMA_DEMAND'))
        elif reg=='JOHOR':
            for capacity,scope in [(2351.,'2026homepagecapacity;noguaranteedspare'),(3000.,'2030contextualprojectionnotfirmallocation')]:
                context.append(dict(region=reg,year=year,metric='municipal_fresh_water_context',modeled=fresh,benchmark=capacity,unit='MLD',ratio=fresh/capacity,direct_raw_fresh_MLD=r['direct_surface_fresh_ML']/365,
                    benchmark_scope=scope+';directriverwaterbypassnotcomparedwithSAJtreatedcapacity',source_keys='integrated:SAJ_CAPACITY;integrated:SAJ_FUTURE'))
            context.append(dict(region=reg,year=year,metric='municipal_expansion_DC_increment',modeled=max(0,r['municipal_fresh_ML']/365-b['municipal_fresh_ML']/365),
                benchmark=3000.-2351.,unit='MLD',ratio=max(0,r['municipal_fresh_ML']/365-b['municipal_fresh_ML']/365)/(3000.-2351.),
                benchmark_scope='grossplanned649MLD;nonDCgrowth,NRW,location,deliveryunresolved;notallocatedheadroom',source_keys='integrated:SAJ_CAPACITY;integrated:SAJ_FUTURE'))
        else:
            for cap,label in [(4429*.0864,'Mar2026availablewater'),(4710*.0864,'2026targetwater;notconfirmedcompletion')]:
                context.append(dict(region=reg,year=year,metric='fresh_water_context',modeled=fresh,benchmark=cap,unit='MLD',ratio=fresh/cap,benchmark_scope=label+';notunusedcapacity',source_keys='integrated:BAT_WATER'))
            # Incremental load above 2026 includes native additions in the proxy baseline: conservative threshold, not a physical peak forecast.
            inc=max(0,r['end_year_average_grid_load_MW']-b['end_year_average_grid_load_MW'])
            offsite_SWRO_MW=r['desalinated_ML']/.9*4/1000/8.76
            existing_nonDC=max(0,761-b['end_year_average_grid_load_MW'])
            for growth in [0.,.03,.06]:
                other=existing_nonDC*((1+growth)**max(0,year-2026)-1)
                for peak_factor in [1.,1.2]:
                    for additional_generation in [0.,400.,860.]:
                        context.append(dict(region=reg,year=year,metric='incremental_power_expansion_threshold',modeled=(inc+offsite_SWRO_MW)*peak_factor+other,benchmark=119.8+additional_generation,
                            expansion_needed_MW=max(0,(inc+offsite_SWRO_MW)*peak_factor+other-119.8-additional_generation),offsite_SWRO_mean_MW=offsite_SWRO_MW,
                            unit='MW',nonDC_growth=growth,DC_operating_peak_factor=peak_factor,
                            conditional_added_generation_MW=additional_generation,benchmark_scope='880.8availableminus761peak=current119.8reserve;400/860areconditionalincrementsnotconfirmedby2030;reserve-marginrequirementnotincluded',
                            source_keys='integrated:BAT_POWER;integrated:BAT_PLAN;integrated:METHOD'))
        # Use delivered volumes / network efficiency to produce treatment quantities. Reuse power remains a memo, not addable.
        for route,volume,lo,mid,hi in [('desalinated',r['desalinated_ML'],3.,4.,5.),('reclaimed',r['reclaimed_ML'],.5,1.,1.5)]:
            aux.append(dict(region=reg,year=year,route=route,delivered_water_ML=volume,plant_product_proxy_ML=volume/.9,
                kWh_m3_low=lo,kWh_m3_reference=mid,kWh_m3_high=hi,energy_GWh_low=volume/.9*lo/1000,energy_GWh_reference=volume/.9*mid/1000,energy_GWh_high=volume/.9*hi/1000,
                plant_intake_ML=volume/.9/.45 if route=='desalinated' else '',plant_brine_ML=volume/.9*(1/.45-1) if route=='desalinated' else '',
                add_to_facility_energy=route=='desalinated',boundary='externalSWROincrement;onsitereusemayalreadybeincludedPUE,doNOTsumreuseenergywithfacility',
                source_keys='integrated:SWRO_ENERGY;integrated:METHOD' if route=='desalinated' else 'integrated:METHOD'))
        if reg=='SG':
            for route,price in [('municipal_fresh',3.24),('reclaimed',2.5)]:
                cost.append(dict(region=reg,year=year,route=route,volume_ML=r[route+'_ML'],currency='SGD',unit_price_per_m3=price,
                    annual_cost_local_million=r[route+'_ML']*price/1000,boundary='publicwaterchargesbeforeGST;includeswaterbornetax;notprojectnegotiatedcontract',source_keys='integrated:PUB_PRICE'))
        elif reg=='JOHOR':
            cost.append(dict(region=reg,year=year,route='municipal_fresh',volume_ML=r['municipal_fresh_ML'],currency='MYR',unit_price_per_m3=5.33,
                annual_cost_local_million=r['municipal_fresh_ML']*5.33/1000,boundary='municipalDCtariffonly;raw/reclaimedpricesunknown;notfullwateropex',source_keys='integrated:SAJ_PRICE'))
        else:cost.append(dict(region=reg,year=year,route='desalinated',volume_ML=r['desalinated_ML'],currency='IDR',unit_price_per_m3='',annual_cost_local_million='',
            boundary='dedicatedSWROpriceunknown;costequalsvolumeML*1000*negotiatedIDR_per_m3;noinventedtariff',source_keys='integrated:METHOD'))
    for pid,power,water,keys in [('BXT-JH-076',300.,1.06,'followup:WF-MSFSPA;integrated:METHOD'),('JHP015',280.,None,'regional:TM280'),('JHP027',145.,None,'regional:EMP145')]:
        for r in projects:
            if r['project_id']!=pid or r['scenario']!='reference':continue
            q=config['projects'][pid];native_full=sum(nump['native_IT_MW'] for nump in phases if nump['project_id']==pid)
            stablelf=config['ramps'][q['ramp_profile']][2][3]
            sat.append(dict(project_id=pid,project_name=next(nump['project_name'] for nump in phases if nump['project_id']==pid),region=r['region'],year=r['year'],end_IT_MW=r['end_year_IT_MW'],required_rated_power_MW=r['end_year_rated_grid_requirement_MW'],
                power_tranche_MW=power,power_shortfall_MW=max(0,r['end_year_rated_grid_requirement_MW']-power),
                required_peak_water_MLD=r['end_year_planning_peak_water_MLD'],water_quota_MLD=water,
                water_shortfall_MLD=max(0,r['end_year_planning_peak_water_MLD']-water) if water is not None else '',
                WUE_ceiling_at_quota=water/(r['end_year_average_IT_load_MW']*.024*1.25) if water and r['end_year_average_IT_load_MW'] else '',
                full_design_IT_MW=native_full,full_design_rated_power_MW=native_full*q['PUE'][1],
                full_design_stable_peak_water_MLD=native_full*stablelf*q['WUE'][1]*.024*1.25,
                full_design_WUE_ceiling=water/(native_full*stablelf*.024*1.25) if water and native_full else '',
                boundary='quota/contractthresholdonly;noactualenergizationclaimed;MSFusion2028supplydateanalyst',source_keys=keys))
    return context,aux,cost,sat

def rankings(regional,projectannual,systemannual,config,phases):
    references={r['region']:r for r in regional if r['scenario']=='reference' and r['year']==2030}
    metrics={s['scenario']:dict(energy_TWh=sum(r['facility_electricity_GWh'] for r in regional if r['scenario']==s['scenario'] and r['year']==2030)/1000,
        water_MLD=sum(r['annual_mean_water_MLD'] for r in regional if r['scenario']==s['scenario'] and r['year']==2030),
        cumulative_deficit_MW_year=sum(r['annual_service_deficit_MW_year'] for r in systemannual if r['scenario']==s['scenario'] and r['year']>=2027),
        end2030_deficit_MW=sum(r['end_year_deferred_IT_MW'] for r in systemannual if r['scenario']==s['scenario'] and r['year']==2030)) for s in config['scenarios']}
    families=defaultdict(list)
    for s in config['scenarios']:
        if s['family']:families[s['family']].append(s['scenario'])
    sensitivity=[]
    for family,names in families.items():
        for metric in metrics['reference']:
            values=[(name,metrics[name][metric]) for name in names]+[('reference',metrics['reference'][metric])]
            low=min(values,key=lambda x:x[1]);high=max(values,key=lambda x:x[1]);ref=metrics['reference'][metric]
            sensitivity.append(dict(family=family,metric=metric,reference=ref,minimum=low[1],maximum=high[1],span=high[1]-low[1],
                low_case=low[0],high_case=high[0],span_relative_to_reference=(high[1]-low[1])/ref if ref else None,
                endpoint_cases=';'.join(names),boundary='differentassumedranges;deterministicimpactrankingnotprobabilityorcrossunitcompositescore'))
    for metric in metrics['reference']:
        subset=sorted([r for r in sensitivity if r['metric']==metric],key=lambda r:-r['span'])
        for rank,r in enumerate(subset,1):r['rank_within_metric']=rank
    pr=[];phasebyproject=defaultdict(list)
    for p in phases:phasebyproject[p['project_id']].append(p)
    for pid,ps in phasebyproject.items():
        rr={r['scenario']:r for r in projectannual if r['project_id']==pid and r['year']==2030};ref=rr['reference']
        pr.append(dict(project_id=pid,project_name=ps[0]['project_name'],region=ps[0]['region'],design_IT_MW=sum(p['native_IT_MW'] for p in ps),
            reference2030_IT_MW=ref['end_year_IT_MW'],energy2030_TWh=ref['facility_electricity_GWh']/1000,water2030_MLD=ref['annual_mean_water_MLD'],
            water_WUE_range_MLD=rr['wue_high']['annual_mean_water_MLD']-rr['wue_low']['annual_mean_water_MLD'],
            energy_LF_range_TWh=(rr['lf_high']['facility_electricity_GWh']-rr['lf_low']['facility_electricity_GWh'])/1000,
            energy_PUE_range_TWh=(rr['pue_high']['facility_electricity_GWh']-rr['pue_low']['facility_electricity_GWh'])/1000,
            shared_system=ps[0]['shared_system'],WUE_basis=ps[0]['WUE_basis'],PUE_basis=ps[0]['PUE_basis'],
            first_research_action='确认室外散热及全园区WUE/补水；共享系统成员另核定净交付份额和配套COD',
            evidence_boundary='impactrankingdependsonnativecapacityscheduleandassumedrange;notexpectedvalueofinformation',source_keys=';'.join(ps[0]['sources'])))
    for metric in ['water_WUE_range_MLD','energy_LF_range_TWh','energy_PUE_range_TWh','water2030_MLD']:
        for i,r in enumerate(sorted(pr,key=lambda r:-r[metric]),1):r[metric+'_rank']=i
    changes=[]
    old=read(ROOT/'data/water_energy_regional_v1/annual_region.csv')
    for r in regional:
        if r['scenario']!='reference':continue
        o=next(x for x in old if x['region']==r['region'] and int(x['year'])==r['year'] and x['parameter_scenario']=='reference')
        changes.append(dict(region=r['region'],year=r['year'],old_D185_energy_TWh=num(o['facility_electricity_GWh'])/1000,new_D187_energy_TWh=r['facility_electricity_GWh']/1000,
            delta_energy_TWh=(r['facility_electricity_GWh']-num(o['facility_electricity_GWh']))/1000,
            old_D185_water_MLD=num(o['annual_mean_water_MLD']),new_D187_water_MLD=r['annual_mean_water_MLD'],delta_water_MLD=r['annual_mean_water_MLD']-num(o['annual_mean_water_MLD']),
            old_end_IT_MW=num(o['end_year_IT_MW']),new_end_IT_MW=r['end_year_IT_MW'],IT_delta_MW=r['end_year_IT_MW']-num(o['end_year_IT_MW']),
            interpretation='parameter+operatingageupdates;nativeITandscheduleunchanged'))
    impacts=[]
    for sid in [s['system_id'] for s in config['systems']]:
        base=sum(r['annual_service_deficit_MW_year'] for r in systemannual if r['system_id']==sid and r['scenario']=='reference' and r['year']>=2027)
        for s in config['scenarios']:
            rows=[r for r in systemannual if r['system_id']==sid and r['scenario']==s['scenario'] and r['year']>=2027];end=rows[-1]
            impacts.append(dict(system_id=sid,scenario=s['scenario'],label=s['label'],cumulative2027_2030_deficit_MW_year=sum(r['annual_service_deficit_MW_year'] for r in rows),
                delta_deficit_vs_reference_MW_year=sum(r['annual_service_deficit_MW_year'] for r in rows)-base,
                end2030_requested_IT_MW=end['end_year_requested_IT_MW'],end2030_serviceable_IT_MW=end['end_year_serviceable_IT_MW'],
                end2030_deficit_MW=end['end_year_deferred_IT_MW'],baseline_deficit_MW_year=sum(r['baseline_service_deficit_MW_year'] for r in rows),
                fresh_backup_GL=sum(r['fresh_backup_ML'] for r in rows)/1000,limiting_constraints=end['limiting_constraints']))
    return sensitivity,pr,changes,impacts,metrics

def dayone_delivery(projectannual,config,phases):
    """The largest Johor combined scope is not silently mapped into Semangar."""
    q=config['projects']['JHP006'];rows=[]
    keys=list(dict.fromkeys(next(p['sources'] for p in phases if p['project_id']=='JHP006')+['macro:BMG10','macro:KTPHAND','macro:KTPRUN']))
    for r in projectannual:
        if r['project_id']!='JHP006' or r['scenario'] not in ['low','reference','high']:continue
        for share in [.25,.4,.5]:
            rows.append(dict(project_id='JHP006',year=r['year'],scenario=r['scenario'],KTP_capacity_share_assumption=share,NTP_capacity_share_assumption=1-share,
                end_IT_MW=r['end_year_IT_MW'],KTP_IT_proxy_MW=r['end_year_IT_MW']*share,NTP_IT_proxy_MW=r['end_year_IT_MW']*(1-share),
                KTP_peak_water_requirement_MLD=r['end_year_planning_peak_water_MLD']*share,
                KTP_current_river_product_proxy_MLD=9.,KTP_future_product_proxy_MLD=20.7,
                KTP_selected_product_proxy_MLD=9. if int(r['year'])<2028 else 20.7,
                KTP_selected_water_shortfall_MLD=max(0,r['end_year_planning_peak_water_MLD']*share-(9. if int(r['year'])<2028 else 20.7)),
                KTP_WUE_ceiling_current9=9./(r['end_year_average_IT_load_MW']*.024*1.25*share) if r['end_year_average_IT_load_MW'] else '',
                NTP_peak_municipal_requirement_MLD=r['end_year_planning_peak_water_MLD']*(1-share),NTP_confirmed_net_water_capacity_MLD='',
                combined_required_rated_power_MW=r['end_year_rated_grid_requirement_MW'],confirmed_MW_electrical_contract='',
                power_scope='SEC1613MWResourcesisIT;poweredlandsupportsarrangedpowerbutnot1613MWutilitysupply',
                water_scope='10/23MLDtreatmentmatchedtoKTPasananalogue;*.9recovery;2028expansionCODanalyst;riverwaterisfresh',
                boundary='capacity60/40referenceor75/25,50/50notobservedallocation;NTPmunicipalunknown;notmemberofSemangarLP',source_keys=';'.join(keys)))
    return rows

def sequential_decomposition(phases,config,regional):
    old={r['phase_id']:r for r in read(ROOT/'data/water_energy_regional_v1/phase_parameters.csv')}
    stages=[];ref=copy.deepcopy(config['scenarios'][0]);ref['constant_lf']=.65
    for tag,changePUE,changeWUE,age in [('old',False,False,False),('PUE',True,False,False),('WUE',True,True,False),('age',True,True,True)]:
        ps=copy.deepcopy(phases)
        for p in ps:
            if not changePUE:p['PUE']=[num(old[p['phase_id']]['pue_reference'])]*3
            if not changeWUE:p['WUE']=[num(old[p['phase_id']]['wue_reference'])]*3
        s=copy.deepcopy(ref)
        if age:s['constant_lf']=None
        _,rr,_=annual_account(ps,config,s,False)
        stages.append((tag,{(r['region'],r['year']):r for r in rr}))
    rows=[]
    for region in REGIONS:
        for year in YEARS:
            previous=None
            for tag,values in stages:
                r=values[(region,year)]
                rows.append(dict(region=region,year=year,step=tag,energy_TWh=r['facility_electricity_GWh']/1000,water_MLD=r['annual_mean_water_MLD'],
                    delta_energy_TWh=(r['facility_electricity_GWh']-previous['facility_electricity_GWh'])/1000 if previous else 0.,
                    delta_water_MLD=r['annual_mean_water_MLD']-previous['annual_mean_water_MLD'] if previous else 0.,
                    boundary='exactordereddecompositionold>PUE>WUE>LFage;orderdependentnotcausal'))
                previous=r
    return rows

def figure_outputs(tables):
    plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False,'axes.edgecolor':'#cccccc','text.color':'#333333','axes.labelcolor':'#333333','savefig.facecolor':'white'})
    colors=['#477f99','#819b72','#b28b62'];fig,axs=plt.subplots(1,2,figsize=(10,4.3))
    rows=[r for r in tables['old_new_delta'] if r['year']==2030]
    for ax,old,new,label in [(axs[0],'old_D185_energy_TWh','new_D187_energy_TWh','Facility electricity (TWh/year)'),(axs[1],'old_D185_water_MLD','new_D187_water_MLD','Direct water (MLD, annual mean)')]:
        x=np.arange(3);ax.bar(x-.18,[r[old] for r in rows],width=.36,color='#d9d9d9',label='D185 uniform load')
        bars=ax.bar(x+.18,[r[new] for r in rows],width=.36,color=colors,label='D187 phase age + parameters')
        ax.set_xticks(x,REGIONS);ax.set_ylabel(label);ax.grid(axis='y',color='#eeeeee');ax.set_axisbelow(True)
        for bar,r in zip(bars,rows):ax.text(bar.get_x()+bar.get_width()/2,bar.get_height(),f'{r[new]:.1f}',ha='center',va='bottom',fontsize=9)
        ax.set_ylim(0,max(max(r[old],r[new]) for r in rows)*1.2)
    axs[0].set_title('a, 2030 electricity');axs[1].set_title('b, 2030 direct water');axs[0].legend(frameon=False,fontsize=8)
    fig.suptitle('Same native IT and schedule; revised demand assumptions');fig.tight_layout()
    for ext in ['pdf','png']:fig.savefig(OUT/('01_annual_refresh.'+ext),dpi=300)
    plt.close(fig)
    sens=[r for r in tables['sensitivity_ranking'] if r['metric']=='cumulative_deficit_MW_year'];sens=sorted(sens,key=lambda r:-r['span'])[:10]
    # English plot labels; Chinese details retained in workbook/report.
    labels={'联动低水技术':'Paired low-water cooling','WUE':'WUE envelope','LF':'Electrical load envelope','供水延期':'Water COD +1 year','协同交付':'Water/power COD +/-1 year','共享分配':'DC water allocation','干旱与可用率':'Drought + availability','Semangar份额':'Semangar DC share','送电延期':'Power COD +1 year','PUE':'PUE envelope','季节峰值':'Peak-water factor','SWRO份额':'SWRO DC share','NDP覆盖解释':'NDP contract overlap','客户冗余解释':'Customer feed redundancy','鲜水后备':'Unlimited fresh-water backup','Semangar3条件扩建':'Conditional Semangar3','负载爬坡':'Uniform vs age-based load','BW扩容':'BW power option','回用产水率':'Reuse recovery','启动PUE':'Startup PUE overhead','SWRO流量口径':'SWRO feed/product basis','雨水后备':'Rain backup fails'}
    fig,ax=plt.subplots(figsize=(10,5.3));y=np.arange(len(sens))
    lo=[r['minimum']-r['reference'] for r in sens];hi=[r['maximum']-r['reference'] for r in sens]
    ax.barh(y,lo,color='#819b72',label='Lower waiting than reference');ax.barh(y,hi,color='#b28b62',label='Higher waiting than reference')
    ax.axvline(0,color='#666666',lw=.8);ax.set_yticks(y,[labels.get(r['family'],r['family']) for r in sens]);ax.invert_yaxis()
    ax.set_xlabel('Change in conditional service deficit, 2027–2030 (IT MW-years)');ax.grid(axis='x',color='#eeeeee');ax.set_axisbelow(True)
    ax.set_title('Three shared systems: deterministic sensitivity ranges');ax.legend(frameon=False,fontsize=8,loc='lower right');fig.tight_layout()
    for ext in ['pdf','png']:fig.savefig(OUT/('02_sensitivity_ranking.'+ext),dpi=300)
    plt.close(fig)
    write('figure01_data',rows);write('figure02_data',sens)
    dump(DATA/'figure_checks.json',dict(same_IT_all_regions=all(abs(r['IT_delta_MW'])<1e-7 for r in rows),panels=2,
        sensitivity_metric='cumulative_deficit_MW_year',ranking_by='assumedrange span',range_type='notconfidenceinterval'))
    (OUT/'FIGURE_NOTES.md').write_text('Figures describe 2030 demand proxies and conditional service waiting under fixed working asset capacities. Same229nativeleafphases. Direct-water boundaries remain approximate. Sensitivity envelopes are deterministic assumptions, not confidence intervals. Per-project LP priority is not a forecast. CSV panel values are in data/water_energy_integrated_v1/figure01_data.csv and figure02_data.csv.\n')

def publish_conclusions(metrics):
    """Small reader summary generated from existing numerical tables, callable alone."""
    ref=metrics['reference'];tech=metrics['low_water_tech'];delayed=metrics['both_delay']
    regional=[r for r in read(DATA/'annual_region.csv') if r['scenario']=='reference' and r['year']=='2030']
    systems=[r for r in read(DATA/'system_annual.csv') if r['scenario']=='reference' and r['year']=='2030']
    ms=next(r for r in read(DATA/'standalone_quotas.csv') if r['project_id']=='BXT-JH-076' and r['year']=='2030')
    day=next(r for r in read(DATA/'dayone_delivery.csv') if r['year']=='2030' and r['scenario']=='reference' and num(r['KTP_capacity_share_assumption'])==.4)
    bat=next(r for r in read(DATA/'regional_context.csv') if r['region']=='BATAM' and r['year']=='2030' and r['metric']=='incremental_power_expansion_threshold' and num(r['nonDC_growth'])==0 and num(r['DC_operating_peak_factor'])==1 and num(r['conditional_added_generation_MW'])==0)
    sens=sorted([r for r in read(DATA/'sensitivity_ranking.csv') if r['metric']=='cumulative_deficit_MW_year'],key=lambda r:int(r['rank_within_metric']))
    s='# 本版主要判断与补查次序\n\n'+f"已完成125项目范围、229叶分期的新参数年度总账及三个共享系统的36情景计算，原IT／Phase沿用。采用用户允许的宏观近似：设计、公开合同、运营商及地区类比、明确假设均可用于初步判断；合理范围不当置信区间，代理不当实测。\n\n"
    s+='2030参考需求：\n\n|地区|设施用电TWh/年|直接用水MLD（年均）|\n|---|---:|---:|\n'
    for r in regional:s+=f"|{r['region']}|{num(r['facility_electricity_GWh'])/1000:.2f}|{num(r['annual_mean_water_MLD']):.2f}|\n"
    s+='\n新增分期逐年爬坡使用电低于旧统一负载账；SG湿式冷却代理补全使直接用水上调。水源替换与总WUE分开，回用或海淡不直接降低总用水指标。2026截止日存量是全年等效，未来是计划需求；均不是实测历史消费。\n\n'
    s+='三个系统的2030条件待服务IT容量分别为'+ '、'.join(f"{r['system_id']} {num(r['end_year_deferred_IT_MW']):.0f}MW" for r in systems)+f"。2027–2030合计待服务量{ref['cumulative_deficit_MW_year']:.0f}MW年；水电交付均晚一年时增至{delayed['cumulative_deficit_MW_year']:.0f}MW年。它们是固定工作供给约束下的模型量，不是已经确认的延期或客户排序。\n\n"
    s+='按累计待服务量的范围跨度，最敏感的五组是'+ '、'.join(r['family'] for r in sens[:5])+ '。不同量纲分别排序，组合压力情景不能理解为单项因果影响；排序也取决于所设范围。\n\n'
    s+=f"低补水与电力存在交换：只让三共享系统的新增分期改用WUE≤0.10且PUE增加0.10，三地总直接用水从{ref['water_MLD']:.1f}降至{tech['water_MLD']:.1f}MLD，但设施用电增加{tech['energy_TWh']-ref['energy_TWh']:.2f}TWh/年。水侧瓶颈减少后，Nongsa／Kabil条件待服务量反而增至{tech['end2030_deficit_MW']:.0f}MW；其参考为{num(next(r for r in systems if r['system_id']=='NONGSA_KABIL')['end_year_deferred_IT_MW']):.0f}MW。这是技术反事实，不是已实施改造或改造收益预测。\n\n"
    s+=f"最大组合DayOne Johor要同时补NTP净配额与KTP河水扩建：40%容量分给KTP时，2030峰值需水约{num(day['KTP_peak_water_requirement_MLD']):.2f}MLD，高于9MLD现有净产水代理；20.7MLD扩建代理可覆盖参考需求，但园区匹配及2028交付是工作假设。SEC1613MW Resources是IT，不能填作电力合同。\n\n"
    s+=f"MSFusion的2030参考峰值需水{num(ms['required_peak_water_MLD']):.2f}MLD，比1.06MLD公开配额高{num(ms['water_shortfall_MLD']):.2f}MLD；对应当期负载的WUE需约≤{num(ms['WUE_ceiling_at_quota']):.2f}L/kWh才能在此配额内。全200MW终期、稳定期并保留1.25峰值系数时，阈值约≤{num(ms['full_design_WUE_ceiling']):.2f}。配额不等于实送。\n\n"
    s+=f"Batam另需区域发电扩容：即使非DC增长为零、运行峰值取平均负载、没有额外备用率要求，新DC及厂外海淡相对于2026备用的2030最低扩容阈值仍约{num(bat['expansion_needed_MW']):.0f}MW。400/860MW规划只作条件增量，其中860为2032总规划，包含400合作，不能相加或声称2030已经投运。园区已签MVA不替代区域发电交付。\n\n"
    s+='下一轮实证补查优先为DayOne Johor、YTL Kulai／West的散热方式与用水边界；Semangar净分水及YTL扩容；MY07／Computility净产水接口；NDP／Altiva／BW合同覆盖与送电；Batam海淡产水口径、取排水、施工COD及新增电源。全部原事实缺口保留工作去向，未被代理改成实证解决。\n\n[31页Excel](SG_JOHOR_BATAM_WATER_ENERGY_INTEGRATED.xlsx) · [完整方法与范围](REVIEW.md) · [数据及成果包](DATA_AND_OUTPUTS.zip)。数值来源：annual_region、system_annual、scenario_metrics、standalone_quotas、dayone_delivery、regional_context与sensitivity_ranking。\n'
    (OUT/'CONCLUSIONS.md').write_text(s)

SHEETS=[('00_读我','readme'),('01_三地年度总账','annual_region'),('02_年度项目','annual_project'),('03_229分期年度','annual_phase'),
    ('04_125项目参数','project_parameters'),('05_补查队列','gap_disposition'),('06_229分期参数','phase_parameters'),('07_逐参数采用','parameter_adoption'),
    ('08_负载爬坡','load_ramps'),('09_年度水源','annual_water_sources'),('10_新旧差异','old_new_delta'),('11_差异分解','decomposition'),
    ('12_共享资产','shared_assets'),('13_共享成员','shared_members'),('14_系统年度','system_annual'),('15_约束用量','constraint_usage'),
    ('16_系统分期分配','system_phase_allocation'),('17_系统时间段','system_intervals'),('18_2030交付阈值','supply_thresholds'),
    ('19_交付情景影响','scenario_impacts'),('20_敏感性排序','sensitivity_ranking'),('21_项目补查优先级','project_priority'),
    ('22_全区域资源背景','regional_context'),('23_水处理能耗','treatment_energy'),('24_水费条件','water_cost'),('25_独立配额筛查','standalone_quotas'),
    ('26_情景参数','scenario_parameters'),('27_证据与冲突','evidence_updates'),('28_来源','sources'),('29_检索记录','search_log'),('30_DayOne组合交付','dayone_delivery')]

def publish(tables,metrics,config):
    wb=Workbook();wb.remove(wb.active)
    for name,key in SHEETS:
        rows=tables[key];ws=wb.create_sheet(name);fields=list(dict.fromkeys(k for r in rows for k in r)) or ['status'];ws.append(fields)
        for r in rows:
            ws.append([json.dumps(r.get(k),ensure_ascii=False) if isinstance(r.get(k),(list,dict)) else r.get(k) for k in fields])
        ws.freeze_panes='A2';ws.auto_filter.ref=ws.dimensions
        for cell in ws[1]:cell.font=Font(bold=True,color='FFFFFF');cell.fill=PatternFill('solid',fgColor='365C70');cell.alignment=Alignment(wrap_text=True)
        ws.row_dimensions[1].height=32
        for j,keyname in enumerate(fields,1):ws.column_dimensions[ws.cell(1,j).column_letter].width=min(45,max(13,len(keyname)+2))
        for row in ws.iter_rows(min_row=2):
            for c in row:
                if isinstance(c.value,float):c.number_format='0.000'
                if isinstance(c.value,str) and len(c.value)>32767:raise ValueError('Excelcelltoolong')
    wb.save(OUT/'SG_JOHOR_BATAM_WATER_ENERGY_INTEGRATED.xlsx')
    rr=[r for r in tables['annual_region'] if r['scenario']=='reference' and r['year']==2030]
    sr=[r for r in tables['system_annual'] if r['scenario']=='reference' and r['year']==2030]
    top=sorted([r for r in tables['sensitivity_ranking'] if r['metric']=='cumulative_deficit_MW_year'],key=lambda r:r['rank_within_metric'])[:8]
    priority=sorted(tables['project_priority'],key=lambda r:r['water_WUE_range_MLD_rank'])[:10]
    text='''# 新参数年度总账＋共享约束＋敏感性排序\n\n覆盖125项目范围、229原叶分期、2026–2030；原IT、日期、实现率不改。53项目沿用D186，余72补运营商/地区/年代代理，所有项目均给参考值、合理范围、边界和来源。2026存量按全年等效，不是实际历史账。新增分期从原计划实物可用日按0–12、12–24、24+月负载爬坡；商业出租率不当电负载。\n\n[下载31页Excel](SG_JOHOR_BATAM_WATER_ENERGY_INTEGRATED.xlsx)。`01`三地年度、`04`参数、`14`共享年度、`18`阈值、`20`敏感性、`21`补查排序、`22`区域背景、`30`DayOne组合交付。\n\n## 2030参考需求\n\n|地区|IT MW（年末）|设施用电TWh/年|直接用水MLD（年均）|年末峰值水MLD|\n|---|---:|---:|---:|---:|\n'''
    for r in rr:text+=f"|{r['region']}|{r['end_year_IT_MW']:.1f}|{r['facility_electricity_GWh']/1000:.2f}|{r['annual_mean_water_MLD']:.2f}|{r['end_year_planning_peak_water_MLD']:.2f}|\n"
    text+='\n年均水与年末峰值水分别用于资源总量与配套容量检查，不互换。WUE原始取水/耗水/冷却边界尚不完全一致，当前是直接用水宏观代理。低/高包络是确定性假设范围，不是概率或置信区间。\n\n## 三共享系统的交付边界\n\n|系统|2030请求IT MW|条件可服务IT MW|待服务IT MW|\n|---|---:|---:|---:|\n'
    for r in sr:text+=f"|{r['system_id']}|{r['end_year_requested_IT_MW']:.1f}|{r['end_year_serviceable_IT_MW']:.1f}|{r['end_year_deferred_IT_MW']:.1f}|\n"
    text+='''\n条件可服务量由固定供给假设和逐分期水电系数求得；不能理解为实际延期、实际停供或真实项目分配。三个系统共21项目、66叶，只覆盖区域库存的子集。Nongsa和Kabil独立；West31MLD是Semangar下游串联边界；IWK12MLD是污水进料，不是12MLD净水，MY07/Computility各4MLD接口单列。AT拟建WPP独立于IWK，容量未知，保留D185固定需求阈值1.480MLD作为工作资产，不能按新版水需求自动放大。电网充分供给代理同样保留原固定值，并未获得对应新合同。\n\n既有供给无量化数据者，以新版参考存量需求设一次供给假设；敏感性时不跟着需求扩容。高压力端若无法保障既有存量，单列baseline待服务量，先保障既有、再最大化新增。所有客户合同与设备包络仍不等于发电余量。额外市政后备只作为未落实的反事实上界。\n\n## 敏感性与下一轮补查\n\n按照2027–2030累计条件待服务量的变动范围排序：\n\n'''
    for r in top:text+=f"{r['rank_within_metric']}. **{r['family']}**：范围跨度{r['span']:.0f} MW年，参考{r['reference']:.0f} MW年；端点{r['low_case']}／{r['high_case']}。\n"
    text+='\n这是所设范围内的影响排序。用电TWh、用水MLD及待服务MW年另列，不能混成统一分数。参数上下端、技术联动、资产容量、分水份额和延期分别可复算。低水技术只应用三共享系统新增分期，WUE降至不超过0.10且PUE增加0.10/0.15，是反事实替代方案；未宣称项目已经安装。\n\n项目水量不确定性优先级（2030 WUE合理范围的水量跨度）：\n\n'
    for r in priority:text+=f"- {r['project_name']}（{r['project_id']}）：{r['water_WUE_range_MLD']:.2f} MLD；{r['first_research_action']}。\n"
    text+='''\n## 本轮新增有用证据与区域扩容筛查\n\n- Batam水系统：BP Batam 2026-03披露供水4,429升/秒，改善目标4,710升/秒，净增281升/秒≈24.28MLD；不能把局部850升/秒工程加到总量。容量、可分配余量和实际到厂交付不是同一数量。\n- NDP供水：2026-08官方称Duriangkang为主、Nongsa为补充。与2026-10部分“不用水库”采访表述冲突，保留有日期的工作链；不当最新逐租户计量结论。未来SWRO单列，实际产水口径/分水份额/COD尚未完全落实。\n- Batam电力：2026-03可供880.8MW、峰值761MW、备用119.8MW。用新增DC平均负载及1.2倍运行峰值代理，与非DC年增长0/3/6%相结合，计算扩容需求。400/860MW只作计划条件增量；860是2032规划总增量，400合作已经在其中，不能相加，也未确认2030交付。筛查不含维持额外备用率，因而只是最低扩容阈值。\n- SG用PUB约440百万英制加仑/日需求及EMA2024约58TWh用电作历史/现况背景，不叫供给余量。Johor采用SAJ主页2351MLD产水能力与2030约3000MLD二级目标；649MLD差额不是已分给数据中心的净剩余。\n- Nxera KC2改用FY2025同年度PUE1.79/WUE2.72，避免把FY2026 PUE1.75与旧水量拼接。GDD一期5.2MW低水代理来自运营方air-cooled表述，20MW扩建不外推同技术。Neutra闭式水冷不当成零耗水。\n\n来源见Excel`27/28`及数据来源登记；本轮公开资料与本地证据复用均有去向。MSFusion1.06MLD/300MW、TM280MW与Empyrion145MW另列配额阈值，避免只研究三个共享池而漏掉已知较小配额。\n\n## 水处理能耗与水费条件\n\n海淡采用3–5、参考4kWh/m³；SG公开3.5作地区技术锚点，不是Batam实测。按到厂量÷0.9输配率折回厂产水，再估进料与浓盐水（回收率0.45）。厂外海淡能耗可以作为外部增量；回用0.5–1.5kWh/m³仅工作范围，可能已在设施PUE中，单列备忘不加总。没有把SWRO全部64.8MLD额定产水当成DC全年实际用量。\n\nSG市政3.24/NEWater2.50 SGD/m³（税前GST）及Johor数据中心5.33 MYR/m³按对应水源量估账；原水/回用/海淡协商价、电价未披露，保留费用条件式，不假装获得完整OPEX，也不跨货币相加。\n\n## 已补齐与仍待实证\n\n宏观分析缺口已形成可计算的全覆盖工作层：125项目参数、229分期年度、三系统配套边界、区域扩容筛查和多参数排序均已完成。原417条事实补查队列逐条补工作去向，未把代理写成实证已解决。剩余实证优先：大容量室外散热与全园区WUE；Semangar/DC专属净份额及YTL扩容合同；MY07/Computility进料到净产水接口和ATWPP定量；NDP/Altiva/BW合同嵌套及实际送电；SWRO产水/进料口径、取排水与施工COD；跨园区区域新增发电及非DC竞争。现阶段不必等这些全部透明才使用宏观结果。\n\n复算：`python src/assemble_water_energy_integrated.py` → `python src/build_water_energy_integrated.py` → `python src/check_water_energy_integrated.py`。原IT/Phase及D184–D186输出保留；新版所有CSV和manifest在`data/water_energy_integrated_v1/`。\n'''
    (OUT/'REVIEW.md').write_text(text)
    table='<table><tr><th>Region</th><th>2030 IT MW</th><th>TWh/year</th><th>Direct water MLD</th></tr>'+''.join(f"<tr><td>{r['region']}</td><td>{r['end_year_IT_MW']:.1f}</td><td>{r['facility_electricity_GWh']/1000:.2f}</td><td>{r['annual_mean_water_MLD']:.2f}</td></tr>" for r in rr)+'</table>'
    text+='\nDayOne Johor为NTP/KTP组合，不把全部容量放入Semangar池。`30`按KTP25/40/50%分拆峰值需求，分别比较9MLD现有河水净产水代理与20.7MLD条件扩建。10/23MLD处理量到KTP的匹配及2028扩建日期是工作假设；NTP专属净配额未披露。SEC1613MW Resources是IT口径，不填成1613MW电力合同。\n'
    (OUT/'REVIEW.md').write_text(text)
    page='''<!doctype html><html lang="zh"><meta charset="utf-8"><title>SG/Johor/Batam 水电综合分析</title><style>body{max-width:1100px;margin:40px auto;font:16px system-ui;color:#333;line-height:1.65;padding:0 20px}table{border-collapse:collapse}td,th{padding:10px 25px;border-bottom:1px solid #ddd}img{width:100%;margin:25px 0}a{color:#365c70}pre{white-space:pre-wrap;font:inherit}</style><h1>新参数年度总账＋共享约束＋敏感性排序</h1><p>125项目 · 229叶分期 · 2026–2030 · 36情景。宏观工作代理，非实测或确定停供预测。</p><p><a href="SG_JOHOR_BATAM_WATER_ENERGY_INTEGRATED.xlsx">下载31页Excel</a> · <a href="REVIEW.md">完整说明</a> · <a href="DATA_AND_OUTPUTS.zip">数据与成果包</a></p>'''+table+'<img src="01_annual_refresh.png"><img src="02_sensitivity_ranking.png"><details><summary>方法、边界与补查次序</summary><pre>'+html.escape(text)+'</pre></details></html>'
    (OUT/'INDEX.html').write_text(page)

def main():
    DATA.mkdir(exist_ok=True);OUT.mkdir(parents=True,exist_ok=True)
    config=json.loads((DATA/'decisions.json').read_text());native=read(ROOT/'data/water_energy_base_v1/phase_base.csv')
    phases,projectparams,adoption,ramps=make_parameters(native,config);assets=prepare_assets(phases,config)
    # Demand family models are retained at regional/project level for all36 scenarios; 3macroenvelopes at leaf level.
    annual=[];regional=[];projects=[];systems=[];usages=[];alloc=[];intervals=[]
    for s in config['scenarios']:
        aa,rr,pr=annual_account(phases,config,s,s['scenario'] in ['low','reference','high'])
        if s['scenario'] in ['low','reference','high']:annual+=aa
        regional+=rr;projects+=pr
        ss,uu,al,it=shared_constraints(phases,assets,config,s,True)
        systems+=ss;usages+=uu;alloc+=al;intervals+=it
        print('scenario',s['scenario'],'complete',flush=True)
    water=[dict(region=r['region'],project_id=r['project_id'],phase_id=r['phase_id'],year=r['year'],scenario=r['scenario'],water_type=k,
        water_ML=r[k+'_ML'],mean_MLD=r[k+'_ML']/365,scope='unconstrainednominalroutingnotdeliveredactual') for r in annual for k in TYPES]
    context,aux,cost,sat=ancillary(regional,projects,config,phases)
    # Reuse exact local contract sourcekeys; aliases below resolved to source registers.
    srcmap={r['source_key']:r for r in config['sources']}
    for row in sat:
        if row['project_id']=='BXT-JH-076':row['source_keys']=';'.join(next(p['sources'] for p in phases if p['project_id']=='BXT-JH-076'))
        else:row['source_keys']=';'.join(next(p['sources'] for p in phases if p['project_id']==row['project_id']))
    sensitivity,priority,changes,impacts,metrics=rankings(regional,projects,systems,config,phases)
    thresholds=[]
    for sid in [s['system_id'] for s in config['systems']]:
        rows=[r for r in usages if r['system_id']==sid and r['scenario']=='reference' and r['year']==2030];last=max(r['interval_start'] for r in rows)
        thresholds+=[{k:r[k] for k in ['system_id','constraint_id','resource','available','unconstrained_requirement','shortfall','unit','source_boundary']} for r in rows if r['interval_start']==last]
    members=[]
    for s in config['systems']:
        for pid in s['project_ids']:
            pp=[p for p in phases if p['project_id']==pid];members.append(dict(system_id=s['system_id'],project_id=pid,project_name=pp[0]['project_name'],leaf_rows=len(pp),
                full_design_IT_MW=sum(p['native_IT_MW'] for p in pp),pool='Kabil' if pid in ['BPP003','BPP006'] else 'Nongsa' if s['system_id']=='NONGSA_KABIL' else s['system_id'],
                membership_basis=s['membership'],boundary='Semangarregionalmembershipcandidate;ATWPPindependentfeed;nointerpooltransfer'))
    gaps=read(ROOT/'data/water_energy_base_v1/gap_queue.csv');pmap={p['project_id']:p for p in phases};rankmap={r['project_id']:r for r in priority}
    for r in gaps:
        linked=[p for p in r['linked_project_ids'].split(';') if p in pmap]
        r['D187_macro_disposition']='annual_parameters_and_delivery_proxies_available' if linked else 'nonadditive_or_unlinked_originalscope_retained'
        r['D187_factual_status']='unchanged_original_evidence_gap'
        r['D187_shared_systems']=';'.join(sorted(set(pmap[p]['shared_system'] for p in linked if pmap[p]['shared_system'])))
        r['D187_priority_water_rank']=min((rankmap[p]['water_WUE_range_MLD_rank'] for p in linked),default='')
        r['D187_next_action']='confirmmeterboundary/heat_rejection/netallocation/COD;useworkingproxyuntilavailable'
    updates=[dict(source_key=r['source_key'],claim=r.get('adopted_claim',''),period=r.get('reference_period',''),source_url=r['url'],
        evidence_class='explicitanalystassumption' if not r['url'] else 'operatorinterview' if r['source_key']=='integrated:GDD' else 'secondaryprojection' if r['source_key']=='integrated:SAJ_FUTURE' else 'primarypubliccontext',
        applicability='datedregionalcontext/workingparameter;notallsitefirmdelivery',remaining_boundary='NDP route contradictsOct5interview;preservedtimedconflict' if r['source_key']=='integrated:BAT_ROUTE' else '') for r in config['sources'] if r['source_key'].startswith('integrated:')]
    phaseout=[]
    for p in phases:
        r={k:v for k,v in p.items() if k not in ['PUE','WUE','sources']};r['source_keys']=';'.join(p['sources'])
        for field in ['PUE','WUE']:
            for mode,v in zip(['low','reference','high'],p[field]):r[field+'_'+mode]=v
        phaseout.append(r)
    searchlog=[dict(search_id='INTWEB'+str(i),capture=str(path.relative_to(ROOT)),request=json.loads(path.read_text())['request'],
        searched_on='2026-10-07',disposition='captured;selectedclaimsinsources;errorsandnonadoptedresultsretained') for i,path in enumerate(sorted((DATA/'raw').glob('web*.json')),1)]
    tables=dict(readme=[dict(topic='scope',description='125projects229leaves;36scenarios;3systems21projects66leaves;2026–2030'),
        *[dict(topic='method',description=s) for s in config['methods']]],phase_parameters=phaseout,project_parameters=projectparams,parameter_adoption=adoption,load_ramps=ramps,
        annual_phase=annual,annual_region=regional,annual_project=projects,annual_water_sources=water,shared_assets=assets,shared_members=members,
        system_annual=systems,constraint_usage=usages,system_phase_allocation=alloc,system_intervals=intervals,supply_thresholds=thresholds,
        scenario_impacts=impacts,sensitivity_ranking=sensitivity,project_priority=priority,old_new_delta=changes,decomposition=sequential_decomposition(phases,config,regional),
        regional_context=context,treatment_energy=aux,water_cost=cost,standalone_quotas=sat,gap_disposition=gaps,scenario_parameters=config['scenarios'],
        evidence_updates=updates,sources=config['sources'],search_log=searchlog,dayone_delivery=dayone_delivery(projects,config,phases))
    for key,rows in tables.items():write(key,rows)
    dump(DATA/'scenario_metrics.json',metrics);figure_outputs(tables);publish(tables,metrics,config);publish_conclusions(metrics)
    inputs=[ROOT/'data/water_energy_base_v1/phase_base.csv',ROOT/'data/water_energy_base_v1/gap_queue.csv',ROOT/'data/water_energy_regional_v1/phase_parameters.csv',
        ROOT/'data/water_energy_regional_v1/shared_assets.csv',ROOT/'data/water_energy_regional_v1/annual_region.csv',ROOT/'data/water_energy_cooling_v1/decisions.json',ROOT/'WATER_ENERGY_RESEARCH_POLICY.md',
        DATA/'decisions.json',ROOT/'src/assemble_water_energy_integrated.py',ROOT/'src/build_water_energy_integrated.py',ROOT/'src/check_water_energy_integrated.py']
    files=sorted(DATA.glob('*.csv'))+[DATA/'scenario_metrics.json',DATA/'figure_checks.json']+sorted(OUT.glob('*'))
    files=[p for p in files if p.is_file() and p.suffix!='.zip']
    dump(DATA/'manifest.json',dict(decision_id='D187',status='BUILT_PENDING_INDEPENDENT_CHECK',counts={k:len(v) for k,v in tables.items()},
        inputs=[dict(path=str(p.relative_to(ROOT)),sha256=sha(p)) for p in inputs],raw_captures=[dict(path=str(p.relative_to(ROOT)),sha256=sha(p)) for p in sorted((DATA/'raw').glob('*'))],
        outputs=[dict(path=str(p.relative_to(ROOT)),sha256=sha(p)) for p in files],
        primary_keys=dict(phase_parameters=['phase_id'],project_parameters=['project_id'],annual_phase=['phase_id','year','scenario'],annual_region=['region','year','scenario'],
            annual_project=['project_id','year','scenario'],system_annual=['system_id','year','scenario']),
        denominators='229disjointnativeleaves125scopes;3sharedsystems21scopes66leaves;2026baselineequivalent;365days/8760hours',
        scientific_scope='macroproxiesexplicitassumptions;nominalwaterboundariesnotfullyharmonized;notactualresourceheadroomoroutageforecast'))
    print('BUILT',len(config['scenarios']),'scenarios',len(config['sources']),'sources',flush=True)
if __name__=='__main__':main()
