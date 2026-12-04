"""Resolve real identities, never default to the first matching slot in a multi-plan/day context."""
import re
import target_resolver as tr


def plan_id(plan):
    return plan.get('meal_plan_id') or plan.get('plan_id')


def remember(state, plan, reset=False):
    # reset is retained for old callers but intentionally ignored: numbering is
    # stable for the lifetime of this conversation.
    plans = list(state.get('v21_plans') or [])
    if plan_id(plan) is None: raise ValueError('后端未返回真实方案 ID')
    for i, item in enumerate(plans):
        if str(plan_id(item)) == str(plan_id(plan)):
            plan['display_index']=item.get('display_index',i+1);plans[i] = plan; break
    else:
        plan['display_index']=len(plans)+1;plans.append(plan)
    state['v21_plans'] = plans
    state['current_plan'] = plan
    state['active_plan_id'] = plan_id(plan)


def registry(state):
    return state.get('v21_plans') or ([state['current_plan']] if state.get('current_plan') else [])


def resolve_plan(state,args):
    plans = registry(state)
    if not plans: raise ValueError('还没有可定位的方案，请先生成方案')
    index = args.get('plan_index')
    if index is None:
        if len(plans) != 1: raise ValueError('有多份方案，请说明是第几份方案')
        return plans[0]
    if type(index) is not int or not 1 <= index <= len(plans): raise ValueError('方案序号无效，请指定已有方案')
    return plans[index-1]


def resolve_slot(plan,args):
    slots = plan.get('slots') or []
    mt = {'早餐':'早','午餐':'午','晚餐':'晚','breakfast':'早','lunch':'午','dinner':'晚'}.get(args.get('meal_type'),args.get('meal_type'))
    day = args.get('day_index'); exact = args.get('slot_date')
    if day is not None:
        dates = sorted({s.get('slot_date') for s in slots if s.get('slot_date')})
        if type(day) is not int or not 1 <= day <= len(dates): raise ValueError('方案日期序号无效')
        if exact and exact != dates[day-1]: raise ValueError('日期与第几天不一致')
        exact = dates[day-1]
    matches = [s for s in slots if (not mt or s.get('meal_type') == mt) and (not exact or s.get('slot_date') == exact)]
    if len(matches) != 1: raise ValueError('请明确该方案中的日期（第几天）及餐次')
    return matches[0]


_DISH_PAREN = re.compile(r'[（(].*?[）)]')
_DISH_MODIFIER = re.compile(r'^(?:少油|少盐|低油|低盐|少糖|无糖|清炒|清蒸|水煮|白灼|凉拌|家常|快手|简易)+')
_MEAL_PREFIX = re.compile(r'^(?:今天|明天|后天|今日|明日)?(?:早餐|午餐|晚餐|午饭|晚饭|早上|中午|晚上)的?')


def _dish_core(value):
    s = str(value or '').strip()
    s = _DISH_PAREN.sub('', s)
    s = _DISH_MODIFIER.sub('', s)
    return s.strip()


def dish_name_matches(text, name):
    """用户口语菜名 vs 餐卡完整菜名。

    例：「午餐的番茄炒蛋」匹配「少油番茄炒蛋（少盐）」；
    先做整串包含，再剥掉餐次前缀、括号后缀和少油/少盐等修饰词后比较。
    """
    text = str(text or '').strip()
    name = str(name or '').strip()
    if not text or not name:
        return False
    if text == name or text in name or name in text:
        return True
    t = _dish_core(_MEAL_PREFIX.sub('', text))
    n = _dish_core(name)
    return bool(t and n and (t == n or t in n or n in t))


def _slot_has_dish(slot, text):
    selected = slot.get('selected_candidate') or next((c for c in slot.get('candidates',[]) if c.get('candidate_id') == slot.get('selected_candidate_id')), None)
    if not selected:
        return False
    return any(dish_name_matches(text, d.get('name')) for d in selected.get('dishes') or [])


def resolve_dish(slot, text):
    selected = slot.get('selected_candidate') or next((c for c in slot.get('candidates',[]) if c.get('candidate_id') == slot.get('selected_candidate_id')), None)
    if not selected: raise ValueError('餐位无选中候选')
    if not text: raise ValueError('请说明要替换哪一道菜')
    dishes = [d for d in selected.get('dishes',[]) if text == d.get('name') or text == d.get('dish_id')]
    if not dishes: dishes = [d for d in selected.get('dishes',[]) if dish_name_matches(text, d.get('name'))]
    if len(dishes) != 1: raise ValueError('未能唯一定位菜式，请使用卡片中的具体菜名')
    return dishes[0]['dish_id']


def explicit_target(message, args, preserve=False):
    """Only trust a plan/day ordinal or date grounded in the actual user message.

    preserve=True 用于「上一轮已追问、这一轮只回菜名」的场景：消息里没有目标时，
    保留上一轮已经解析出的 plan/day/date，而不是一律清空。
    """
    args = dict(args)
    numbers = {"一":1,"二":2,"两":2,"三":3,"四":4,"五":5,"六":6,"七":7,"八":8,"九":9,"十":10}
    def number(value): return int(value) if value.isdigit() else numbers[value]
    indices = tr.plan_indices(message)
    if len(indices)>1:
        raise ValueError('请唯一指定一份方案')
    if indices: args['plan_index'] = indices[0]
    elif not preserve: args['plan_index'] = None
    m = re.search(r"第\s*([0-9]+|[一二两三四五六七八九十])\s*天",message)
    if m: args['day_index'] = number(m.group(1))
    elif not preserve: args['day_index'] = None
    m = re.search(r"\d{4}-\d{1,2}-\d{1,2}|\d{4}年\d{1,2}月\d{1,2}日",message)
    if m: args['slot_date'] = m.group(0)
    else:
        rel_date = tr.relative_date(message)
        if rel_date: args['slot_date'] = rel_date
        elif not preserve: args['slot_date'] = None
    # Month/day without year is not safe to infer across years; ask for exact date if needed.
    m = re.search(r"(早餐|早饭|早上|早晨|午餐|午饭|中午|午间|晚餐|晚饭|晚上|晚间)", message)
    if m:
        meal_map = {
            '早饭': '早餐', '早上': '早餐', '早晨': '早餐',
            '午饭': '午餐', '中午': '午餐', '午间': '午餐',
            '晚饭': '晚餐', '晚上': '晚餐', '晚间': '晚餐',
        }
        args['meal_type'] = meal_map.get(m.group(1), m.group(1))
    return args


def _replace_reply(new_slot):
    selected = new_slot['selected_candidate']
    names = '、'.join(d['name'] for d in selected['dishes'])
    flags = selected.get('reason_codes') or []
    warnings = [label for key,label in [('macro_range_relaxed','营养近似结果'),('oil_salt_unknown','油盐数据不完整'),('allergen_unverified','过敏原未核查'),('partial_match','部分匹配（没有同时满足全部食材）')] if key in flags]
    reply = f"已调整 {new_slot['slot_date']} {new_slot['meal_type']}餐：{names}。其他餐位不变，方案仍待确认。"
    if warnings: reply += '注意：'+'、'.join(warnings)+'。'
    return reply


def _resolve_edit_target(bc,state,args,message,*,preserve_target=False):
    """定位待修改的方案/餐位，返回 (plan, slot, args)。"""
    args = explicit_target(message,args,preserve=preserve_target)
    cached_plans=registry(state)
    plans=[]
    for cached in cached_plans:
        actual=bc.get_meal_plan(plan_id(cached))
        if str(plan_id(actual))!=str(plan_id(cached)):raise ValueError('后端返回的方案 ID 不一致，已停止操作')
        plans.append(actual)
    old_dish_name=args.get('old_dish_name')
    slot_filter=None
    if old_dish_name and any(_slot_has_dish(s,old_dish_name) for p in plans for s in p.get('slots') or []):
        # 只对真正含旧菜名的餐位做解析；同名菜在多天时仍交给日期/餐次继续收窄。
        slot_filter=lambda slot:_slot_has_dish(slot,old_dish_name)
    target=tr.resolve(plans,message,args,slot_filter=slot_filter)
    plan,slot=target.plan,target.slot
    if plan.get('status') != 'candidates': raise ValueError('方案已生效（已固定），不能直接修改。如需调整，请重新生成一份覆盖该餐次的方案，确认后选择「替换」取代当前方案。')
    return plan,slot,args


def execute(bc,state,name,args,message,*,preserve_target=False):
    plan,slot,args = _resolve_edit_target(bc,state,args,message,preserve_target=preserve_target)
    payload = dict(meal_plan_id=plan_id(plan),meal_slot_id=slot['meal_slot_id'],expected_candidate_id=slot['selected_candidate_id'],
                   exclude_ingredients=args.get('exclude_ingredients') or [],soft_avoid=args.get('soft_avoid') or [])
    if name == 'regenerate_slot':
        payload['keep_dish_ids'] = [resolve_dish(slot,x) for x in args.get('keep_dish_names') or []]
        updated = bc.regenerate_slot(**payload)
    else:
        payload['dish_id'] = resolve_dish(slot,args.get('old_dish_name'))
        payload['replacement_query'] = args.get('replacement_query') or ''
        # 不自动授权「营养近似」落库：默认 allow_approximate=False，唯一可行解是近似结果时后端会拒绝，
        # 由上层把「需明确同意近似结果」如实告诉用户（BUG-039 / data_quality 三态语义）。
        # 用户明确同意后，retry_replace() 才会带 allow_approximate=True 重试一次。
        payload['allow_approximate'] = bool(args.get('allow_approximate'))
        updated = bc.replace_dish(**payload)
    remember(state,updated)
    new_slot = next(s for s in updated['slots'] if s['meal_slot_id'] == slot['meal_slot_id'])
    return updated,_replace_reply(new_slot)


def preview_replace(bc,state,args,message):
    """只读：返回该餐位可替换的前几个方向，不落库。"""
    plan,slot,args = _resolve_edit_target(bc,state,args,message)
    payload = dict(meal_plan_id=plan_id(plan),meal_slot_id=slot['meal_slot_id'],
                   expected_candidate_id=slot['selected_candidate_id'],
                   exclude_ingredients=args.get('exclude_ingredients') or [],
                   soft_avoid=args.get('soft_avoid') or [])
    payload['dish_id'] = resolve_dish(slot,args.get('old_dish_name'))
    payload['replacement_query'] = args.get('replacement_query') or ''
    result = bc.preview_dish_replace(**payload) or {}
    return result.get('options') or []


def retry_replace(bc,state,payload):
    """用户明确同意营养近似后，用后端下发的精确 payload 重试一次。"""
    body = dict(payload or {})
    body['allow_approximate'] = True
    updated = bc.replace_dish(**body)
    remember(state,updated)
    new_slot = next(s for s in updated['slots'] if s['meal_slot_id'] == body['meal_slot_id'])
    return updated,_replace_reply(new_slot)


PROPERTIES = {'plan_index':{'type':'integer','description':'用户指定第几份方案，未指定且只有一份可省略'},
              'day_index':{'type':'integer','description':'方案中第几天'},'slot_date':{'type':'string','description':'用户明确给出的 YYYY-MM-DD'},
              'meal_type':{'type':'string','enum':['早餐','午餐','晚餐']},
              'exclude_ingredients':{'type':'array','items':{'type':'string'}},
              'soft_avoid':{'type':'array','items':{'type':'string'}}}
TOOLS = [
    {'type':'function','function':{'name':'regenerate_slot','description':"重新生成整顿餐次（早餐/午餐/晚餐）。当用户说「换早餐」「早餐换成 A + B」「某餐我想吃…」或想把单菜餐卡改成多道菜组合时，必须调用此工具。",
     'parameters':{'type':'object','properties':{**PROPERTIES,'keep_dish_names':{'type':'array','items':{'type':'string'}}}}}},
    {'type':'function','function':{'name':'replace_dish',"description": "仅用于把当前餐卡中【已存在的某一道具体菜】一对一替换成另一道菜。严禁在「把早餐/午餐/晚餐换成…」「换成 A + B 多道菜」时调用。若后端返回「仅换一道菜无法满足营养目标」，先询问用户是否接受近似结果；用户明确同意后，才可带 allow_approximate=true 重试一次。",
     'parameters':{'type':'object','properties':{**PROPERTIES,'old_dish_name':{'type':'string', "description": "必须严格等于当前餐卡中已存在的具体菜名，未指明旧菜时禁止调用此工具"},'replacement_query':{'type':'string','description':'指定替代食材或菜名；未要求时留空'},'allow_approximate':{'type':'boolean','description':'仅在用户明确同意「营养近似结果」时传 true；默认 false，禁止自行授权'}},'required':['old_dish_name']}}},
    {'type':'function','function':{'name':'preview_replace_dish',"description": "只读预览：当用户只说「换掉某道菜」、没说换成什么时，先调用此工具获取 2-3 个可选方向，向用户列出并让其选择；不要直接调用 replace_dish 自动挑一个。用户选定后再用 replace_dish 带 replacement_query。",
     'parameters':{'type':'object','properties':{**PROPERTIES,'old_dish_name':{'type':'string', "description": "要换掉的当前餐卡菜名"},'replacement_query':{'type':'string','description':'用户已指定的替代食材或菜名；未指定时留空，由工具返回可选方向'}},'required':['old_dish_name']}}},
]
