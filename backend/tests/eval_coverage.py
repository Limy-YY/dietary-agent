# -*- coding: utf-8 -*-
"""IMP-089 覆盖评测：域内不误杀 + 域外不噪声。

与 `eval_recall.py` 的区别：
- `eval_recall.py` 直接调 SQL 函数，测「召回」；
- 本脚本调 `_search_hybrid`（含 IMP-089 结果侧门槛），测「文档检索最终交给 Agent 的结果」；
- 食材每 100g 成分召回路（IMP-088）单独维护，不混入本脚本的域内/域外判定。

用法（在 backend 目录，配好 DATABASE_URL / EMBEDDING_*）：
    python tests/eval_coverage.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import text

from app.db import SessionLocal
from app.routers import agent

# 覆盖 eval_recall 的 24 条 + 几条长尾说法。值 = 期望命中的 stable_key。
IN_DOMAIN: dict[str, str] = {
    "高血压人群怎么吃": "topic:hypertension_diet",
    "糖尿病患者怎么控制血糖": "topic:diabetes_diet",
    "高血脂饮食建议": "topic:hyperlipidemia_diet",
    "痛风尿酸高不能吃什么": "topic:hyperuricemia_diet",
    "脂肪肝怎么吃": "topic:fatty_liver_diet",
    "慢性肾病饮食注意": "topic:ckd_diet",
    "孕妇孕期营养补充": "topic:pregnancy_nutrition",
    "哺乳期妈妈吃什么好": "topic:lactation_nutrition",
    "老年人营养注意什么": "topic:elderly_nutrition",
    "儿童营养怎么搭配": "topic:child_nutrition",
    "减脂怎么吃": "topic:weight_loss_diet",
    "平衡膳食餐盘怎么搭": "topic:balance_plate",
    "钠和钾怎么平衡": "topic:sodium_potassium_balance",
    "全谷杂粮怎么当主食": "topic:whole_grain_staple",
    "过敏食材怎么替代": "topic:allergen_substitution",
    "剩菜剩饭怎么处理安全": "topic:food_safety_leftover",
    "生吃食物有风险吗": "topic:raw_food_risk",
    "钙每天要补多少": "nutrient:calcium:overview",
    "缺铁吃什么补铁": "nutrient:iron:overview",
    "锌的作用和食物来源": "nutrient:zinc:overview",
    "维生素C每天摄入多少": "nutrient:vitamin_c:overview",
    "维生素A缺乏会怎样": "nutrient:vitamin_a:overview",
    "膳食纤维每天吃多少": "nutrient:dietary_fiber:overview",
    "钠每天摄入多少合适": "nutrient:sodium:overview",
    # IMP-089 长尾：靠 aliases / 字面支持命中
    "隔夜菜能吃吗": "topic:food_safety_leftover",
    "剩菜怎么保存": "topic:food_safety_leftover",
    "咖啡会影响钙吸收吗": "nutrient:calcium:overview",
    "骨质疏松吃什么": "nutrient:calcium:overview",
    # IMP-090 口语别名回归
    "三高怎么吃": "topic:hypertension_diet",
    "夜里看不清": "nutrient:vitamin_a:overview",
    "腿抽筋吃什么": "nutrient:calcium:overview",
    "脚气病吃什么": "nutrient:vitamin_b1:overview",
    "晒太阳补维D": "nutrient:vitamin_d:overview",
}

OUT_OF_DOMAIN: list[str] = [
    "地中海饮食靠谱吗",
    "生酮饮食适合我吗",
    "量子纠缠对饮食有影响吗",
    "区块链和营养有什么关系",
    "苹果手机值得买吗",
    "股票明天会涨吗",
    "世界杯冠军是谁",
    "星座运势怎么看",
]


def main() -> int:
    db = SessionLocal()
    failures: list[str] = []
    try:
        id2key = {
            int(doc_id): key
            for doc_id, key in db.execute(text(
                "SELECT knowledge_doc_id, stable_key FROM knowledge.knowledge_doc "
                "WHERE NOT is_deleted"
            )).all()
        }

        print(f"===== 域内 {len(IN_DOMAIN)} 条（应命中期望文档）=====")
        for query, expected in IN_DOMAIN.items():
            items, method, diag = agent._search_hybrid(query, 5, db)
            keys = [id2key.get(int(i.doc_id)) for i in items if i.doc_id]
            ok = expected in keys
            print(f"  {'[OK]' if ok else '[FAIL]'} [{method}] {query} -> {keys[:3]}")
            if not ok:
                failures.append(f"域内未命中：{query} 期望 {expected}，实际 {keys}（rejected={diag.get('rejected')}）")

        print(f"\n===== 域外 {len(OUT_OF_DOMAIN)} 条（应为 no_hit 且空）=====")
        for query in OUT_OF_DOMAIN:
            items, method, diag = agent._search_hybrid(query, 5, db)
            ok = (not items) and method == "no_hit"
            print(f"  {'[OK]' if ok else '[FAIL]'} [{method}] {query} -> items={len(items)} rejected={diag.get('rejected')}")
            if not ok:
                failures.append(f"域外漏放：{query} -> method={method}, items={len(items)}")
    finally:
        db.close()

    if failures:
        print("\n[FAIL]")
        for line in failures:
            print("  -", line)
        return 1

    print(f"\n[OK] 域内 {len(IN_DOMAIN)}/{len(IN_DOMAIN)} 命中，域外 {len(OUT_OF_DOMAIN)}/{len(OUT_OF_DOMAIN)} 拒答")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
