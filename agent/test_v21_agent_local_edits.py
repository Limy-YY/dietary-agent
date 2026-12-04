import copy
import unittest
import local_edits as le
class ResolveTests(unittest.TestCase):
    def setUp(self):
        self.p={'meal_plan_id':11,'slots':[{'meal_slot_id':1,'slot_date':'2026-11-20','meal_type':'早'},{'meal_slot_id':2,'slot_date':'2026-11-21','meal_type':'早'}]}
        self.s={};le.remember(self.s,self.p);le.remember(self.s,{'meal_plan_id':12,'slots':[]})
    def test_multi_plan(self):
        with self.assertRaises(ValueError): le.resolve_plan(self.s,{})
        self.assertEqual(le.resolve_plan(self.s,{'plan_index':1})['meal_plan_id'],11)
    def test_multi_day(self):
        with self.assertRaises(ValueError): le.resolve_slot(self.p,{'meal_type':'早餐'})
        self.assertEqual(le.resolve_slot(self.p,{'meal_type':'早餐','day_index':2})['meal_slot_id'],2)
    def test_explicit_target(self):
        self.assertEqual(le.explicit_target('第一份方案第二天早餐换掉鸡蛋',{'plan_index':2,'day_index':1})['plan_index'],1)
        self.assertIsNone(le.explicit_target('早餐换掉鸡蛋',{'plan_index':2})['plan_index'])

    def test_explicit_target_preserve_for_pending(self):
        args = {'plan_index': 2, 'day_index': 1, 'slot_date': '2026-12-20', 'meal_type': '午餐'}
        kept = le.explicit_target('青椒洋葱炒猪肉', args, preserve=True)
        self.assertEqual((kept['plan_index'], kept['day_index'], kept['slot_date']), (2, 1, '2026-12-20'))
        self.assertEqual(kept['meal_type'], '午餐')
        cleared = le.explicit_target('青椒洋葱炒猪肉', args)
        self.assertIsNone(cleared['plan_index'])
        self.assertIsNone(cleared['day_index'])
        self.assertIsNone(cleared['slot_date'])
    def test_resolve_dish_accepts_embedded_name(self):
        slot = {
            'selected_candidate_id': 1,
            'selected_candidate': {
                'candidate_id': 1,
                'dishes': [{'name': '蒜蓉西兰花', 'dish_id': 'DISH-VEG'}],
            },
        }
        self.assertEqual(le.resolve_dish(slot, '今天午餐的蒜蓉西兰花'), 'DISH-VEG')

    def test_resolve_dish_matches_shortened_name(self):
        slot = {
            'selected_candidate_id': 1,
            'selected_candidate': {
                'candidate_id': 1,
                'dishes': [{'name': '少油番茄炒蛋（少盐）', 'dish_id': 'DISH-TOMATO-EGG'}],
            },
        }
        self.assertTrue(le.dish_name_matches('午餐的番茄炒蛋', '少油番茄炒蛋（少盐）'))
        self.assertTrue(le.dish_name_matches('番茄炒蛋', '少油番茄炒蛋'))
        self.assertFalse(le.dish_name_matches('番茄鸡蛋面', '少油番茄炒蛋（少盐）'))
        self.assertEqual(le.resolve_dish(slot, '午餐的番茄炒蛋'), 'DISH-TOMATO-EGG')

    def test_update_preserves_order(self):
        le.remember(self.s,{'meal_plan_id':11,'slots':[]})
        self.assertEqual([p['meal_plan_id'] for p in le.registry(self.s)],[11,12])
PLAN = {
    'meal_plan_id': 1,
    'status': 'candidates',
    'slots': [{
        'meal_slot_id': 10,
        'slot_date': '2026-12-20',
        'meal_type': '午',
        'selected_candidate_id': 20,
        'selected_candidate': {
            'candidate_id': 20,
            'dishes': [{'name': '青椒洋葱炒猪肉', 'dish_id': 'DISH-OLD'}],
            'reason_codes': [],
        },
    }],
}
UPDATED = {
    'meal_plan_id': 1,
    'status': 'candidates',
    'slots': [{
        'meal_slot_id': 10,
        'slot_date': '2026-12-20',
        'meal_type': '午',
        'selected_candidate_id': 21,
        'selected_candidate': {
            'candidate_id': 21,
            'dishes': [{'name': '白萝卜炖牛肉', 'dish_id': 'DISH-BEEF'}],
            'reason_codes': [],
        },
    }],
}


class FakeBC:
    def __init__(self):
        self.kwargs = None

    def get_meal_plan(self, _pid):
        return copy.deepcopy(PLAN)

    def replace_dish(self, **kwargs):
        self.kwargs = kwargs
        return copy.deepcopy(UPDATED)


class AllowApproximateTests(unittest.TestCase):
    def test_tool_schema_exposes_flag(self):
        tool = next(t for t in le.TOOLS if t['function']['name'] == 'replace_dish')
        self.assertIn('allow_approximate', tool['function']['parameters']['properties'])

    def test_execute_passes_user_consent(self):
        bc = FakeBC()
        state = {'v21_plans': [copy.deepcopy(PLAN)], 'current_plan': copy.deepcopy(PLAN)}
        updated, reply = le.execute(
            bc, state, 'replace_dish',
            {'old_dish_name': '青椒洋葱炒猪肉', 'replacement_query': '牛肉和萝卜',
             'allow_approximate': True},
            '把青椒洋葱炒猪肉换成有牛肉和萝卜的',
        )
        self.assertTrue(bc.kwargs['allow_approximate'])
        self.assertEqual(updated['meal_plan_id'], 1)
        self.assertIn('白萝卜炖牛肉', reply)

    def test_execute_defaults_to_false(self):
        bc = FakeBC()
        state = {'v21_plans': [copy.deepcopy(PLAN)], 'current_plan': copy.deepcopy(PLAN)}
        le.execute(
            bc, state, 'replace_dish',
            {'old_dish_name': '青椒洋葱炒猪肉', 'replacement_query': '牛肉和萝卜'},
            '把青椒洋葱炒猪肉换成有牛肉和萝卜的',
        )
        self.assertFalse(bc.kwargs['allow_approximate'])

    def test_preview_replace_returns_options(self):
        class BC:
            def __init__(self): self.kwargs = None
            def get_meal_plan(self, _pid): return copy.deepcopy(PLAN)
            def preview_dish_replace(self, **kwargs):
                self.kwargs = kwargs
                return {'options': [{'name': '杂粮饭', 'approximate': True},
                                    {'name': '蒸玉米', 'approximate': False}]}
        bc = BC()
        state = {}
        le.remember(state, copy.deepcopy(PLAN))
        options = le.preview_replace(
            bc, state, {'old_dish_name': '青椒洋葱炒猪肉'},
            '把午餐的青椒洋葱炒猪肉换掉',
        )
        self.assertEqual([o['name'] for o in options], ['杂粮饭', '蒸玉米'])
        self.assertTrue(bc.kwargs['meal_slot_id'])

    def test_retry_replace_forces_true(self):
        bc = FakeBC()
        state = {}
        updated, reply = le.retry_replace(
            bc, state,
            {'meal_plan_id': 1, 'meal_slot_id': 10, 'expected_candidate_id': 20,
             'dish_id': 'DISH-OLD', 'replacement_query': '牛肉和萝卜'},
        )
        self.assertTrue(bc.kwargs['allow_approximate'])
        self.assertIn('白萝卜炖牛肉', reply)


FRIDAY_PLAN = {
    'meal_plan_id': 77, 'status': 'candidates',
    'slots': [
        {'meal_slot_id': 1, 'slot_date': '2026-12-18', 'meal_type': '早', 'selected_candidate_id': 11,
         'selected_candidate': {'candidate_id': 11, 'reason_codes': [],
                                'dishes': [{'name': '香蕉', 'dish_id': 'DISH-BANANA'},
                                           {'name': '燕麦牛奶粥', 'dish_id': 'DISH-OATS'}]}},
        {'meal_slot_id': 2, 'slot_date': '2026-12-18', 'meal_type': '午', 'selected_candidate_id': 12,
         'selected_candidate': {'candidate_id': 12, 'reason_codes': [],
                                'dishes': [{'name': '白米饭', 'dish_id': 'DISH-RICE'},
                                           {'name': '木耳炒肉片', 'dish_id': 'DISH-PORK'}]}},
        {'meal_slot_id': 3, 'slot_date': '2026-12-18', 'meal_type': '晚', 'selected_candidate_id': 13,
         'selected_candidate': {'candidate_id': 13, 'reason_codes': [],
                                'dishes': [{'name': '杂粮饭', 'dish_id': 'DISH-GRAIN'},
                                           {'name': '清炒西兰花', 'dish_id': 'DISH-BROC'}]}},
    ],
}


class WeekdayDishTargetTests(unittest.TestCase):
    def test_weekday_dish_resolves_to_one_slot(self):
        class BC:
            def __init__(self): self.kwargs = None
            def get_meal_plan(self, _pid): return copy.deepcopy(FRIDAY_PLAN)
            def replace_dish(self, **kwargs):
                self.kwargs = kwargs
                plan = copy.deepcopy(FRIDAY_PLAN)
                plan['slots'][0]['selected_candidate']['dishes'] = [
                    {'name': '苹果', 'dish_id': 'DISH-APPLE'},
                    {'name': '燕麦牛奶粥', 'dish_id': 'DISH-OATS'},
                ]
                return plan
        bc = BC()
        state = {}
        le.remember(state, copy.deepcopy(FRIDAY_PLAN))
        le.execute(
            bc, state, 'replace_dish',
            {'old_dish_name': '香蕉', 'replacement_query': '苹果'},
            '周五的香蕉换成苹果',
        )
        self.assertEqual(bc.kwargs['dish_id'], 'DISH-BANANA')
        self.assertEqual(bc.kwargs['replacement_query'], '苹果')
        self.assertEqual(bc.kwargs['meal_slot_id'], 1)


if __name__=='__main__': unittest.main()
