"""Test catalogue coverage and flexible, bounded combination enumeration."""
import sys, unittest
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app.services.rule_engine.meal_templates import (CATALOG,profile,template_for,iter_template_combos,staple_key,selection_key,retain_pool,non_staple_base_ids,is_breakfast_drink,breakfast_dairy_unique,breakfast_single_fruit,savory_meal_dish)
from app.services.rule_engine.models import DishFacts

def mock(key):
    p=CATALOG['DISH-'+key]
    return SimpleNamespace(dish_id='DISH-'+key,name=p.name)

def combo(*keys): return [mock(k) for k in keys]

def mfact(key,ingredients=()):
    """带主料数据的菜式事实；ingredients=[(食材名, 克数), ...]。"""
    p=CATALOG['DISH-'+key]
    return DishFacts(
        dish_id='DISH-'+key,name=p.name,
        ingredient_amounts=[list(x) for x in ingredients],
        ingredient_roles=[[n,g,'主料'] for n,g in ingredients],
        ingredient_names=[n for n,_ in ingredients],
    )

class TemplateTests(unittest.TestCase):
    def test_catalog(self):
        self.assertEqual(set(CATALOG),{f'DISH-{i:03}' for i in range(1,171)})
        for k,d in CATALOG.items(): self.assertTrue(profile(SimpleNamespace(dish_id=k,name=d.name)).reviewed)
        self.assertFalse(profile(SimpleNamespace(dish_id='DISH-001',name='changed')).reviewed)
        self.assertEqual(profile(mock('121')).commonness,0)
        self.assertEqual(profile(mock('127')).complexity,0)
    def test_only_practical_shape_is_hard(self):
        self.assertIsNone(template_for([], '早'))
        self.assertIsNone(template_for(combo('121','121'), '早'))
        # 早餐最多 4 项（加餐位可含坚果/饮品），5 项才硬拒绝
        self.assertIsNotNone(template_for(combo('121','127','129','131'), '早'))
        self.assertIsNone(template_for(combo('121','127','129','131','148'), '早'))
        self.assertIsNone(template_for(combo('121','127','146','129','131'), '午'))
        changed=SimpleNamespace(dish_id='DISH-001',name='changed')
        self.assertIsNone(template_for([changed], '早'))
    def test_valid(self):
        for keys,mt in [(('030',),'早'),(('059','014'),'早'),(('049','014'),'早'),(('122','127','129'),'早'),(('121','139','146'),'午'),(('058','019','023','045'),'午'),(('046','006','043'),'晚'),(('029','010'),'午'),(('055','005'),'午')]:
            with self.subTest(keys=keys,mt=mt): self.assertIsNotNone(template_for(combo(*keys),mt))
        for keys,mt in [(('030','056'),'早'),(('049','056','014'),'早'),(('121','129','148'),'午'),(('121','131','148'),'晚')]:
            with self.subTest(keys=keys,mt=mt): self.assertIsNotNone(template_for(combo(*keys),mt))

    def test_full_rice_meals_are_not_breakfast_eligible(self):
        rows=list(iter_template_combos([mock('121'),mock('127'),mock('138')],'早'))
        self.assertFalse(any('DISH-061' in {d.dish_id for d in row} for row in rows))
    def test_breakfast_single_drink_rule(self):
        # 双饮品（牛奶+酸奶、豆浆+牛奶）早餐拒绝；午/加餐不受影响
        self.assertIsNone(template_for(combo('129','130'),'早'))
        self.assertIsNone(template_for(combo('128','129'),'早'))
        self.assertIsNotNone(template_for(combo('122','127','129'),'早'))
        self.assertIsNotNone(template_for(combo('129','130'),'午'))
        self.assertIsNotNone(template_for(combo('129','130'),'加餐'))

    def test_breakfast_same_dairy_main_rule(self):
        # 酸奶燕麦片本身含酸奶：再配原味酸奶拒绝，配纯牛奶保留
        oats=mfact('059',[('酸奶',200),('燕麦片',50)])
        milk=mfact('129',[('牛奶',300)])
        yogurt=mfact('130',[('酸奶',100)])
        fruit=mfact('131',[('苹果',100)])
        self.assertIsNone(template_for([oats,yogurt],'早'))
        self.assertIsNotNone(template_for([oats,milk],'早'))
        self.assertIsNotNone(template_for([oats,milk,fruit],'早'))
        # 129+130 由 R1 拦，不是 R2 误伤
        self.assertTrue(breakfast_dairy_unique([milk,yogurt]))
        self.assertFalse(breakfast_dairy_unique([oats,yogurt]))

    def test_dairy_tokens_fall_back_to_ingredient_names(self):
        # 无剂量/无 role 的离线源：退回 ingredient_names 仍能识别重复酸奶
        oats=SimpleNamespace(dish_id='DISH-059',name='酸奶燕麦片',ingredient_names=['酸奶','燕麦片'])
        milk=SimpleNamespace(dish_id='DISH-129',name='纯牛奶',ingredient_names=['牛奶'])
        yogurt=SimpleNamespace(dish_id='DISH-130',name='原味酸奶',ingredient_names=['酸奶'])
        self.assertIsNone(template_for([oats,yogurt],'早'))
        self.assertIsNotNone(template_for([oats,milk],'早'))

    def test_breakfast_single_fruit_rule(self):
        # 燕麦牛奶粥（湿主食）+ 橙子 + 猕猴桃：同一餐两道独立水果，拒绝
        self.assertIsNone(template_for(combo('117','133','138'),'早'))
        # 只配一种水果仍合法；干主食 + 牛奶 + 水果也不受影响
        self.assertIsNotNone(template_for(combo('117','133'),'早'))
        self.assertIsNotNone(template_for(combo('122','129','131'),'早'))
        # 含水果的复合甜碗本身是主食，不占独立水果位
        self.assertIsNotNone(template_for(combo('030','133'),'早'))
        self.assertTrue(breakfast_single_fruit([profile(mock('117')),profile(mock('133'))]))
        self.assertFalse(breakfast_single_fruit([profile(mock('133')),profile(mock('138'))]))
        # 午/加餐不受影响
        self.assertIsNotNone(template_for(combo('133','138'),'加餐'))

    def test_breakfast_enumeration_blocks_two_fruits(self):
        dishes=[mock('117'),mock('133'),mock('138')]
        ids=[{d.dish_id for d in row} for row in iter_template_combos(dishes,'早')]
        self.assertFalse(any({'DISH-133','DISH-138'}<=x for x in ids))
        self.assertTrue(any({'DISH-117','DISH-133'}<=x for x in ids))

    def test_breakfast_no_soup(self):
        # 早餐不配汤羹：小米粥 + 菠菜鸡蛋汤、馒头 + 紫菜蛋花汤均拒绝
        self.assertIsNone(template_for(combo('049','013'),'早'))
        self.assertIsNone(template_for(combo('122','045'),'早'))
        # 小米粥 + 鸡蛋仍合法；加餐不受影响
        self.assertIsNotNone(template_for(combo('049','014'),'早'))
        self.assertIsNotNone(template_for(combo('013','045'),'加餐'))

    def test_lunch_dinner_single_staple(self):
        # 午/晚同餐只允许 1 道主食：米饭 + 面条/复合主食拒绝
        self.assertIsNone(template_for(combo('046','125'),'午'))
        self.assertIsNone(template_for(combo('121','029'),'晚'))
        self.assertIsNotNone(template_for(combo('121','139','146'),'午'))
        self.assertIsNotNone(template_for(combo('029','010'),'午'))

    def test_lunch_dinner_single_soup(self):
        # 米饭 + 菠菜鸡蛋汤 + 紫菜蛋花汤：两道汤拒绝；汤 + 蔬菜 + 米饭仍合法
        self.assertIsNone(template_for(combo('121','013','045'),'午'))
        self.assertIsNone(template_for(combo('121','013','045'),'晚'))
        self.assertIsNone(template_for(combo('013','107'),'午'))
        self.assertIsNotNone(template_for(combo('121','013','148'),'午'))

    def test_savory_meal_dish(self):
        # 生成枚举的正餐菜判定：水果/奶类/坚果/早餐甜碗不计入午/晚默认配餐
        for key in ('131','133','138','129','130','030','059'):
            with self.subTest(key=key): self.assertFalse(savory_meal_dish(mock(key)))
        for key in ('121','013','045','127','148'):
            with self.subTest(key=key): self.assertTrue(savory_meal_dish(mock(key)))

    def test_breakfast_enumeration_applies_rules(self):
        dishes=[mfact('059',[('酸奶',200),('燕麦片',50)]),mfact('129',[('牛奶',300)]),
                mfact('130',[('酸奶',100)]),mfact('131',[('苹果',100)]),mock('127')]
        ids=[{d.dish_id for d in row} for row in iter_template_combos(dishes,'早')]
        self.assertFalse(any({'DISH-129','DISH-130'}<=x for x in ids))
        self.assertFalse(any({'DISH-059','DISH-130'}<=x for x in ids))
        self.assertTrue(any({'DISH-059','DISH-129'}<=x for x in ids))

    def test_full_catalog_enumeration(self):
        ds=[mock(f'{i:03}') for i in range(1,171)]
        for mt in ('早','午','晚'):
            rows=list(iter_template_combos(ds,mt)); keys=[tuple(sorted(d.dish_id for d in c)) for c in rows]
            self.assertGreater(len(rows),10); self.assertEqual(len(keys),len(set(keys)))
            self.assertTrue(all(template_for(c,mt) for c in rows))
            if mt=='早':
                self.assertTrue(all(len(c)<=4 for c in rows))
                self.assertTrue(all(sum(is_breakfast_drink(profile(d)) for d in c)<=1 for c in rows))
                self.assertTrue(any(sum('主食' in profile(d).roles for d in c)==0 for c in rows))
                self.assertTrue(any(sum('主食' in profile(d).roles for d in c)==1 for c in rows))
            else:
                self.assertTrue(all(len(c)<=3 for c in rows))
            self.assertTrue(any(len(c)==2 for c in rows))
            if mt!='早': self.assertFalse(any(d.dish_id in ('DISH-030','DISH-059') for c in rows for d in c))
            print(mt,'template sets',len(rows))
    def test_rank_prefers_unique_in_energy_band(self):
        def c(ids,kcal,score=0,codes=()): return SimpleNamespace(dish_ids=ids,totals={'kcal':kcal},score=score,reason_codes=codes)
        target=SimpleNamespace(kcal=700); prev=[c(['A','B'],700)]
        self.assertLess(selection_key(c(['A','C'],650,.2),target,prev,.2),selection_key(c(['A','B'],700),target,prev,0))
        self.assertGreater(selection_key(c(['A','C'],350),target,prev,0),selection_key(c(['A','B'],700),target,prev,0))

    def test_same_day_avoids_exact_non_staple_and_low_salt_variant(self):
        def c(ids,kcal=700,score=0):
            return SimpleNamespace(dish_ids=ids,totals={'kcal':kcal},score=score,
                                   reason_codes=[],score_breakdown={})
        target=SimpleNamespace(kcal=700,meal_type='晚')
        breakfast=c(['DISH-169','DISH-014'])
        repeated=c(['DISH-122','DISH-014-LS'])
        fresh=c(['DISH-122','DISH-167'])
        self.assertEqual(non_staple_base_ids(breakfast),{'DISH-014'})
        self.assertLess(selection_key(fresh,target,[],0,same_day=[breakfast]),
                        selection_key(repeated,target,[],0,same_day=[breakfast]))

if __name__=='__main__': unittest.main()
