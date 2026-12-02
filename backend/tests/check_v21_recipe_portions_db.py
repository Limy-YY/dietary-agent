"""Read-only recipe audit against the same data source used by the engine.

T2/IMP-047（2026-12-01）对齐 v1.2r4 重排号后的 222 道库：
- 总数断言由 >=110 收紧为 ==222（179 基础 + 43 少盐）。
- 手动复核的 5 道「FLAGGED CASE」随重排号平移 +60（home-basics 61→121、variants 101→161）。
"""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app.db import SessionLocal
from app.services.rule_engine import SqlDataSource
from app.services.rule_engine.portion_policy import ingredient_weights, serving_options, practical_text
from app.services.rule_engine.meal_templates import profile
with SessionLocal() as db:
    rows=SqlDataSource(db).get_dish_facts()
    print('CATALOG',len(rows));assert len(rows)==222
    missing=[];unclear=[];sodium_review=[]
    for d in rows:
        w=ingredient_weights(d)
        if not w or d.energy_kcal is None:missing.append(d.dish_id)
        if not profile(d).reviewed:unclear.append(d.dish_id)
        sodium=d.sodium_mg
        # Total sodium (food + seasoning) is not the same metric as added table salt.
        equiv=None if sodium is None else round(sodium*2.54/1000,3)
        if equiv is None or (d.default_salt_g is not None and equiv>d.default_salt_g+.15):sodium_review.append((d.dish_id,d.name,equiv,d.default_salt_g))
        print(d.dish_id,d.name,'recipe ingredient grams=',w,'kcal=',d.energy_kcal,'sodium mg=',sodium,'total salt equivalent g=',equiv,'added salt g=',d.default_salt_g,'options=',serving_options(d),'display=',practical_text(d,1),flush=True)
    print('MISSING/INVALID RECIPE OR ENERGY',missing,'UNREVIEWED ROLE',unclear)
    print('REVIEW sodium vs added salt (not automatic errors)',sodium_review)
    by={d.dish_id:d for d in rows}
    # v1.2r4 重排号：原 DISH-061/110/072/067/079 平移到 121/170/132/127/139（均 +60）
    for i in ('DISH-121','DISH-170','DISH-132','DISH-127','DISH-139'):
        d=by.get(i);assert d is not None
        print('FLAGGED CASE',i,d.name,ingredient_weights(d),d.energy_kcal,d.sodium_mg)
    assert not missing,'Source records incomplete; do not invent values'
    assert not unclear,'Review catalogue roles'
    db.rollback()
print('PASS read-only completeness audit; food composition accuracy and cooked yields require source review.')
