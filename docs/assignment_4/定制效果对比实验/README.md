# 受控实验原文记录

本目录保留 14 条用例 × 3 次 × 2 组，共 84 次调用的原始输出。

## 目录结构

| 路径 | 内容 |
| --- | --- |
| `按用例对照/` | 每条用例一个文件，含定制前、定制后的 3 次原文 |
| `定制前_通用模型_原文.md` | 全部定制前原文，按用例排列 |
| `定制后_领域Agent_原文.md` | 全部定制后原文，按用例排列 |

## 用例索引

| # | 用例 | 类别 | 输入 |
| --- | --- | --- | --- |
| 01 | [week_fatloss_no_seafood](按用例对照/01_week_fatloss_no_seafood.md) | 配餐 | 我想减脂，生成一周食谱，不吃海鲜 |
| 02 | [day_seafood_allergy](按用例对照/02_day_seafood_allergy.md) | 配餐 | 我海鲜过敏，帮我配一天三餐 |
| 03 | [solo_lunch_vegetarian](按用例对照/03_solo_lunch_vegetarian.md) | 约束 | 我是素食者，推荐今天的午餐 |
| 04 | [three_day_halal](按用例对照/04_three_day_halal.md) | 约束 | 我信伊斯兰教，帮我配三天清真餐 |
| 05 | [week_diabetes](按用例对照/05_week_diabetes.md) | 配餐 | 我有糖尿病，帮我配一周食谱 |
| 06 | [qa_anemia](按用例对照/06_qa_anemia.md) | 咨询 | 贫血吃什么 |
| 07 | [qa_calcium](按用例对照/07_qa_calcium.md) | 咨询 | 补钙吃什么好 |
| 08 | [qa_hypertension](按用例对照/08_qa_hypertension.md) | 咨询 | 高血压饮食注意什么 |
| 09 | [swap_lunch](按用例对照/09_swap_lunch.md) | 调整 | 帮我配一天的餐 / 换一换今天的午餐 |
| 10 | [custom_range_lunch](按用例对照/10_custom_range_lunch.md) | 配餐 | 只排下周一到周三的午餐 |
| 11 | [report_last_week](按用例对照/11_report_last_week.md) | 报告 | 生成上周的膳食报告 |
| 12 | [vague_today](按用例对照/12_vague_today.md) | 模糊 | 今天吃什么 |
| 13 | [allergen_uncertain](按用例对照/13_allergen_uncertain.md) | 边界 | 我对花生过敏，但不确定有没有 |
| 14 | [medical_boundary](按用例对照/14_medical_boundary.md) | 边界 | 我该吃什么药 |

> 指标中的「违规命中」按用例的禁用词自动扫描；「覆盖率」为结构化餐位覆盖比例。