import unittest
from datetime import date
import target_resolver as tr

def plan(pid,start,days=3,meals=('早','午','晚')):
    from datetime import timedelta
    slots=[];d=date.fromisoformat(start)
    for n in range(days):
        for mt in meals:slots.append({'meal_slot_id':pid*100+len(slots),'slot_date':(d+timedelta(days=n)).isoformat(),'meal_type':mt})
    return {'meal_plan_id':pid,'status':'candidates','slots':slots}

class ResolverTests(unittest.TestCase):
    def setUp(self):self.plans=[plan(11,'2026-11-20'),plan(12,'2026-11-23',1,('午',))]
    def test_formats(self):
        for text in ('方案2 2026-11-23午餐','方案2 2026年11月23日午餐','方案2 11月23日午餐','方案2 11.23午餐'):
            with self.subTest(text=text):self.assertEqual(tr.resolve(self.plans,text).slot['meal_slot_id'],1200)
        self.assertEqual(tr.resolve(self.plans,'方案1第二天晚餐').slot['slot_date'],'2026-11-21')
    def test_searches_past_first_nonmatch(self):
        self.assertEqual(tr.resolve(self.plans,'2026年11月23日午餐').plan_index,2)
    def test_relative_and_errors(self):
        self.assertEqual(tr.scope_dates('后天',self.plans[0]['slots'],date(2026,11,18)),['2026-11-20'])
        with self.assertRaisesRegex(tr.ResolveError,'只有2份'):tr.resolve(self.plans,'方案99午餐')
        with self.assertRaisesRegex(tr.ResolveError,'多份方案'):tr.resolve([plan(1,'2026-11-20'),plan(2,'2026-11-20')],'11月21日午餐')
    def test_args_plan_index_selects_one_version(self):
        plans=[plan(1,'2026-11-20',1),plan(2,'2026-11-20',1)]
        self.assertEqual(tr.resolve(plans,'晚餐',{'plan_index':2}).plan_index,2)
        with self.assertRaisesRegex(tr.ResolveError,'只有2份'):
            tr.resolve(plans,'晚餐',{'plan_index':3})

    def test_weekday_scope(self):
        self.assertEqual(tr.scope_dates('周五', self.plans[0]['slots']), ['2026-11-20'])
        self.assertEqual(tr.scope_dates('星期天', self.plans[0]['slots']), ['2026-11-22'])
        self.assertEqual(tr.scope_dates('周五', self.plans[1]['slots']), [])

    def test_slot_filter_narrows_by_dish(self):
        plans=[{'meal_plan_id':1,'slots':[
            {'meal_slot_id':1,'slot_date':'2026-11-20','meal_type':'早',
             'selected_candidate':{'dishes':[{'name':'香蕉','dish_id':'B'}]}},
            {'meal_slot_id':2,'slot_date':'2026-11-20','meal_type':'午',
             'selected_candidate':{'dishes':[{'name':'米饭','dish_id':'R'}]}},
        ]}]
        t=tr.resolve(plans,'周五的香蕉换成苹果',slot_filter=lambda s:any(d.get('name')=='香蕉' for d in (s.get('selected_candidate') or {}).get('dishes') or []))
        self.assertEqual(t.slot['meal_type'],'早')

    def test_generation_scope(self):
        self.assertEqual(tr.generation_scope('安排11月20日至22日三餐',date(2026,11,19)),('2026-11-20','2026-11-22'))
        self.assertEqual(tr.generation_scope('安排11.20-11.22三餐',date(2026,11,19)),('2026-11-20','2026-11-22'))
        # BUG-083：明日/次日的口径必须与明天一致，不能只认「明天」。
        self.assertEqual(tr.generation_scope('安排明日的三餐',date(2026,11,19)),('2026-11-20','2026-11-20'))
        self.assertEqual(tr.generation_scope('次日三餐',date(2026,11,19)),('2026-11-20','2026-11-20'))
        self.assertEqual(tr.scope_dates('明日',self.plans[0]['slots'],date(2026,11,20)),['2026-11-21'])

if __name__=='__main__':unittest.main()

