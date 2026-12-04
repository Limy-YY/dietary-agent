"""Pure candidate construction/validation for exact local edits; no DB writes."""
import re
from math import isfinite
from collections.abc import Sequence
from .models import Candidate, DishPortion
from .candidates import (combo_totals, hard_filter_reasons, hard_budget_failures,
                         _within, _micro_totals, _score, _soft_avoid_hits)
from .quality import dish_roles, structure_penalty, repetition_cost
from .meal_templates import template_for, savory_meal_dish, main_dish, selection_key
from .explain import make_why_text, make_eating_order_advice
from .errors import HardConstraintUnsatisfiable, InsufficientData


def evaluate_portions(portions, target, targets, soft_avoid=(), *, allow_approximate=True):
    if not portions or len({p.dish_id for p in portions}) != len(portions):
        raise HardConstraintUnsatisfiable('菜式为空或重复')
    if any(not isfinite(p.servings) or p.servings <= 0 for p in portions):
        raise HardConstraintUnsatisfiable('份量非法')
    facts = [p.facts for p in portions]
    reasons = [r for f in facts for r in hard_filter_reasons(f, targets)]
    reasons += hard_budget_failures(target, portions)
    if reasons:
        raise HardConstraintUnsatisfiable('；'.join(reasons))
    template = template_for(facts, target.meal_type)
    from .portion_policy import breakfast_shape
    if not template or not breakfast_shape(portions, target.meal_type):
        raise HardConstraintUnsatisfiable('不符合本餐推荐组合：请重新生成本餐')
    totals = combo_totals(portions)
    if totals.get('kcal') is None:
        raise InsufficientData('能量数据缺失')
    passed, failures = _within(target, totals)
    if any(x.startswith(('oil_over:', 'salt_over:')) for x in failures):
        raise HardConstraintUnsatisfiable('；'.join(failures))
    if not passed and not allow_approximate:
        raise HardConstraintUnsatisfiable('营养目标不满足：' + '；'.join(failures))
    micro = _micro_totals(portions)
    score, codes, notes, breakdown = _score(target, totals, micro, targets,
                                            sum(_soft_avoid_hits(f, soft_avoid) for f in facts), facts)
    from .portion_policy import portion_cost
    from .practical_quality import energy_cost, composition_cost
    # Existing unchanged dishes retain their saved portion. New replacements use meal_options.
    structure_score=structure_penalty(facts,target.meal_type)
    portion_score=portion_cost(facts,[p.servings for p in portions],target.meal_type,target)
    energy_score=energy_cost(totals,target)
    composition_score,attributes=composition_cost(facts,[p.servings for p in portions],target.meal_type)
    score += structure_score+portion_score+energy_score+composition_score
    breakdown.update({'structure':round(structure_score+composition_score,4),'portion':round(portion_score,4),
                      'energy_direction':round(energy_score,4),'final':round(score,4),'attributes':attributes if all(getattr(d,'ingredient_amounts',None) for d in facts) else {},'meal_type':target.meal_type,'energy_gap':abs(totals['kcal']-target.kcal)/max(target.kcal,1)})
    codes.append("meal_template_valid")
    notes.append("推荐结构：" + template)
    if not passed:
        codes.append('macro_range_relaxed')
        notes.append('营养近似结果：' + '、'.join(failures))
    if any(totals.get(k) is None for k in ('oil_g', 'salt_g', 'sodium_mg')):
        codes.append('oil_salt_unknown')
    if any(f.allergen_unverified for f in facts):
        codes.append('allergen_unverified')
    if any(p.servings != 1 for p in portions):
        codes.append('portion_optimized')
    main = main_dish(facts)
    c = Candidate(candidate_id=0, rank=0, portions=list(portions), totals=totals,
                  oil_salt={k: totals.get(k) for k in ('oil_g','salt_g','sodium_mg','total_salt_equivalent_g')},
                  micro_estimate=micro, score=score, score_breakdown=breakdown,
                  reason_codes=sorted(set(codes)), notes=notes,
                  signature=(main.dish_id, main.method_text or '', tuple(sorted(p.dish_id for p in portions))))
    c.why_text = make_why_text(c, target, targets)
    c.eating_order_advice = make_eating_order_advice(c)
    return c


#: 用户描述替代菜时的连接词/分隔符：牛肉和萝卜 / 牛肉、萝卜 / 牛肉 萝卜。
_QUERY_SEP = re.compile(r'[和与及+、,，/\\s]+')
#: 「把菜换成有牛肉…」这类前缀，只剥一层意图，不碰真正的食材名。
_QUERY_LEAD = re.compile(r'^(?:有|要|想吃|想换成|换成|换掉|帮我|来|把.{0,8}?换成)(?=.+)')
_QUERY_TAIL = re.compile(r'(?:的|一点|一些|点)$')
#: 口语别名 → 库内食材名；顺序即优先级（「萝卜」默认先白萝卜，再胡萝卜）。
_QUERY_ALIASES = {'萝卜': ('白萝卜', '胡萝卜')}
#: 这些词是做法/形态，不是食材；拼在无分隔词的 query 里时不要当成未知食材。
_QUERY_METHODS = {
    '清炒', '快炒', '炒', '炖', '煮', '蒸', '煎', '炸', '烤', '焖', '烧', '拌',
    '汤', '羹', '凉拌', '清蒸', '红烧', '糖醋', '干锅', '油焖', '卤', '汆', '涮', '焗',
}


def _concepts_in_part(part: str, vocab: set[str]) -> list[str]:
    """从一个片段里按出现顺序抽出食材概念；无法识别的剩余文字也保留为概念。"""
    spans: list[tuple[int, int]] = []
    # 长名优先：先认「白萝卜」，再认别名「萝卜」，避免重复/错位。
    for name in sorted(vocab, key=len, reverse=True) + list(_QUERY_ALIASES):
        start = 0
        while True:
            i = part.find(name, start)
            if i < 0:
                break
            end = i + len(name)
            if not any(s < end and i < e for s, e in spans):
                spans.append((i, end))
            start = end
    spans.sort()
    concepts = [part[s:e] for s, e in spans]
    covered = [False] * len(part)
    for s, e in spans:
        for i in range(s, e):
            covered[i] = True
    leftover = ''.join(ch for i, ch in enumerate(part) if not covered[i])
    # 单字（如「炖」的残留）和做法词不当作食材；两字以上的未知词保留，
    # 这样「牛肉榴莲」不会被误当成只找牛肉。
    if len(leftover) >= 2 and leftover not in _QUERY_METHODS:
        concepts.append(leftover)
    return concepts


def parse_dish_query(query: str, dishes) -> list[str]:
    """把「牛肉和萝卜」「牛肉萝卜」「牛肉炖萝卜」拆成有序、去重的概念列表。

    纯函数，只依赖传入的菜式事实；空 query 返回空列表，保持旧「同角色替换」行为。
    """
    query = (query or '').strip()
    if not query:
        return []
    # 「把青椒洋葱炒猪肉换成牛肉萝卜」这类整句：只取「换成/改成」之后的部分，
    # 避免把旧菜名里的食材也当成替代要求。
    for marker in ('换成', '改成', '替换成'):
        if marker in query:
            query = query.split(marker)[-1].strip()
            break
    if not query:
        return []
    vocab = {
        str(name)
        for f in dishes
        for name in (f.ingredient_names or [])
        if name and len(str(name)) >= 2
    }
    concepts: list[str] = []
    for raw in _QUERY_SEP.split(query):
        part = raw.strip()
        for _ in range(3):
            stripped = _QUERY_TAIL.sub('', _QUERY_LEAD.sub('', part).strip()).strip()
            if stripped == part:
                break
            part = stripped
        if part:
            concepts.extend(_concepts_in_part(part, vocab))
    result = list(dict.fromkeys(c for c in concepts if c))
    # 单字/库里没有的短 query（如「鱼」「鸡」「炒」）不要退化成空 query——
    # 保持旧版「整串子串匹配」行为，避免把「鱼」当成「随便换一道」。
    return result or ([query.strip()] if query.strip() else [])


def _concept_hit(concept: str, hay: str) -> float:
    """概念命中分数；别名按优先级给微小分差，让「萝卜」优先白萝卜。"""
    aliases = _QUERY_ALIASES.get(concept)
    if aliases:
        for i, alt in enumerate(aliases):
            if alt in hay:
                return 1.0 - i * 0.01
        return 0.0
    return 1.0 if concept in hay else 0.0


def generation_dishes(dishes):
    """新候选只从生成池取；旧菜解析仍应传全量目录。"""
    return [d for d in dishes if getattr(d, 'is_generation_enabled', True)]


def replace_dish_candidates_detailed(portions, dish_id, dishes, target, targets,
                                     query='', replacement_id=None, soft_avoid=(), previous=(),
                                     eligible_only=False):
    """同 replace_dish_candidates，但额外返回诊断信息供上层如实解释失败原因。

    返回 ``(pool, diagnostics)``；pool 已按「概念全命中优先 → 原 selection_key」排序。
    diagnostics 仅含定位原因所需的最小信息，不暴露整库菜名。
    """
    old = next((p for p in portions if p.dish_id == dish_id), None)
    if old is None:
        raise InsufficientData('指定菜式不在当前候选')
    from .meal_templates import base_dish_id
    used = {p.dish_id for p in portions}
    role = dish_roles(old.facts) - {'复合菜', '未知'}
    terms = parse_dish_query(query, dishes) if query and not replacement_id else []
    min_hits = max(1, (len(terms) + 1) // 2)
    full: list[Candidate] = []
    partial: list[Candidate] = []
    scores: dict[int, float] = {}
    diag = {'query_terms': terms, 'matched_dishes': [], 'partial_dishes': [],
            'meal_ineligible': [], 'rejected': []}
    for f in dishes:
        if f.dish_id in used or (replacement_id and f.dish_id != replacement_id):
            continue
        if eligible_only and not getattr(f, 'is_generation_enabled', True):
            continue
        if not terms and not replacement_id and base_dish_id(f.dish_id)==base_dish_id(dish_id):continue
        is_full = True
        hit_score = 0.0
        hay = ''
        if terms:
            hay = ' '.join([f.name or '', *[str(n) for n in (f.ingredient_names or [])]])
            hit_score = sum(_concept_hit(t, hay) for t in terms)
            hits = sum(1 for t in terms if _concept_hit(t, hay) > 0)
            if hits == 0 or (hits < len(terms) and hits < min_hits):
                continue
            is_full = hits == len(terms)
        # 午/晚只换正餐菜：与生成枚举同口径，避免「换成苹果/牛奶」把加餐类食材塞进正餐。
        # 命中查询的菜名记进 meal_ineligible，供上层如实解释「这属于早餐/加餐食材」。
        if target.meal_type in ('午', '晚') and not savory_meal_dish(f):
            if terms and hit_score > 0:
                diag['meal_ineligible'].append(f.name)
            continue
        if terms:
            if is_full:
                diag['matched_dishes'].append(f.name)
            else:
                diag['partial_dishes'].append(f.name)
        if not terms and not replacement_id and role and not (role & dish_roles(f)):
            continue
        # Only the replacement's portion may change. Other portions are exactly preserved.
        from .practical_quality import meal_options
        for amount in meal_options(f,target):
            new = [DishPortion(facts=f, servings=amount) if p.dish_id == dish_id else p for p in portions]
            try:
                c = evaluate_portions(new, target, targets, soft_avoid)
            except (HardConstraintUnsatisfiable, InsufficientData) as exc:
                if is_full and len(diag['rejected']) < 8:
                    diag['rejected'].append({'dish': f.name, 'reason': str(exc)})
                continue
            if not is_full:
                missing = [t for t in terms if _concept_hit(t, hay) == 0]
                c.reason_codes = sorted(set(c.reason_codes) | {'partial_match'})
                c.notes.append('部分匹配：未同时找到' + '、'.join(missing))
            scores[id(c)] = hit_score
            (full if is_full else partial).append(c)
    diag['matched_dishes'] = list(dict.fromkeys(diag['matched_dishes']))[:8]
    diag['partial_dishes'] = list(dict.fromkeys(diag['partial_dishes']))[:8]
    # 全命中优先；没有全命中时才退化为部分匹配（且至少命中一半概念）。
    pool = full or partial
    return sorted(pool, key=lambda c: (-scores.get(id(c), 0.0),
                                       selection_key(c,target,previous,repetition_cost(c,previous)))), diag


def replace_dish_candidates(portions, dish_id, dishes, target, targets,
                            query='', replacement_id=None, soft_avoid=(), previous=(),
                            eligible_only=False):
    """兼容旧调用方：只返回候选列表。"""
    return replace_dish_candidates_detailed(
        portions, dish_id, dishes, target, targets,
        query, replacement_id, soft_avoid, previous, eligible_only,
    )[0]
