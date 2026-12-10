"""04A labs 결함 재현(수정 전). 실행: cd exp_do04b_optimization && ~/ai_env/bin/python -I phase_a/repro_before_04a.py"""
import sys, math; sys.path.insert(0,'../exp_do04a_knowledge_extension')
import os; os.environ["MEDMAP_UNITTEST_NEVER_REALDATA"]="1"
from md04a import loader as LD
import _common as C
from md04a import labs as LB
import cases_04a as CA
from md04.patient import Event
def run(evs): r,_=LB.interpret(CA.R(evs)); return r
def F(r,l): f=r.fact(l); return f.value+'/'+f.reason
dd=lambda eid,v,u,ref,ru=None,**k: CA.LAB(eid,"DDIMER",v,u,ref_high=ref,ref_source="SYN",basis="FEU",ref_basis="FEU",**k)
print('A 1.0 mg/L vs 500 ng/mL ->', F(run([dd('a',1.0,'mg/L',500)]),'MM:DDIMER_RESULT_NEGATIVE'), '(정답: 1000 ng/mL ≥ 500 → 음성 아님)')
print('B 0.2 mg/L vs 500 ->', F(run([dd('b',0.2,'mg/L',500)]),'MM:DDIMER_RESULT_NEGATIVE'))
print('G equal 500 ->', F(run([dd('g',500,'ng/mL',500)]),'MM:DDIMER_RESULT_NEGATIVE'), '(연산자 미정)')
print('H NaN ->', F(run([dd('h',float('nan'),'ng/mL',500)]),'MM:DDIMER_RESULT_NEGATIVE'))
print('H neg ->', F(run([dd('h2',-5,'ng/mL',500)]),'MM:DDIMER_RESULT_NEGATIVE'))
print('K 정상범위만 ->', F(run([dd('k',300,'ng/mL',500)]),'MM:DDIMER_RESULT_NEGATIVE'), '(기준 종류 구분 없음)')
EG=CA.EG
print('eGFR 과거 단위오류 ->', F(run([CA.LAB('g0','EGFR',50,'mg/dL',days=-120), CA.LAB('g1','EGFR',50,EG)]),'egfr_persistent_lt_60_ge_3mo'))
r=run([CA.LAB('g0','EGFR',50,EG,days=-120), CA.LAB('g1','EGFR',50,EG)])
print('eGFR 파생 근거 출처 ->', [dict(e.provenance) for e in r.events if e.concept=='egfr_persistent_lt_60_ge_3mo'])
print('bool 값 ->', F(run([CA.LAB('gb','EGFR',True,EG)]),'egfr_lt_30'))
print('eGFR NaN ->', F(run([CA.LAB('gn','EGFR',float('nan'),EG)]),'egfr_ge_30'), F(run([CA.LAB('gn','EGFR',float('nan'),EG)]),'egfr_lt_30'))
b=Event('x','P1','RAW:BNP','PRESENT',kind='LAB',observed_at=CA.t(minutes=-60),available_at=CA.t(minutes=-60),value=900,unit='pg/mL',ref_high=100,provenance=(('lab_concept','BNP'),('loinc','33762-6'),('ref_source','S')))
print('lab_concept BNP vs LOINC NT-proBNP ->', F(run([b]),'LAB:BNP_ABOVE_LAB_REFERENCE'), F(run([b]),'LAB:NTPROBNP_ABOVE_LAB_REFERENCE'))
r=run([CA.H1(),CA.LAB('rr','RR',26,'/min'),CA.LAB('hr','HR',100,'/min'),CA.LAB('sa','SAO2',90,'%')])
print('composite 출처 ->', [(e.available_at, dict(e.provenance)) for e in r.events if e.concept=='rome_moderate_criteria_met'])
r=run([CA.LAB('g0','EGFR',25,EG,days=-1), CA.LAB('g1','EGFR',status='PENDING')])
print('이전 확정 + 최신 대기 ->', F(r,'egfr_lt_30'))
