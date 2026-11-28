# 电商销售与用户复购分析

这是一项适合数据分析入门的个人项目练习。用四张模拟源表，还原一条从 SQL 清洗、销售分析、复购分析到 Excel 核对和 Power BI 展示的流程。销售分析期为 2025 年 1 月至 6 月，数据截至 2025 年 7 月 15 日。

## 第一次打开

1. 解压项目包，双击 `看板与SQL演示.html`。网页可以离线查看。
2. 进入「SQL 分步演示」。依次阅读五条查询，预测每条查询的结果，再点「查看执行结果」。页面展示项目的 SQLite 实际执行结果。
3. 打开 `Excel指标核对.xlsx`，亲手用 6 月复购人数除以符合观察条件的人数。再切到看板的「30 天复购」，把首购月份选为 `2025-06`，对比两边数字。

完成第一轮建议预留 20 分钟。独立跑 SQL 并做下面的练习，建议再预留 30～45 分钟。

## 1. 看懂数据表

| 源文件 | 每行代表什么 | 关键字段 |
| --- | --- | --- |
| `data/raw/customers.csv` | 一位用户 | `customer_id`、`signup_date` |
| `data/raw/products.csv` | 一个商品 SKU | `sku`、`category`、`list_price_cents` |
| `data/raw/orders.csv` | 一笔订单 | `order_id`、`customer_id`、`order_date`、`status` |
| `data/raw/order_items.csv` | 一条订单明细的一个版本 | `line_id`、`revision`、`order_id`、`sku`、`quantity`、`gross_cents`、`refund_cents` |

金额字段以分为单位。`gross_cents` 是已含数量的整行实付，部分退款从实付中扣除。源数据里的空白退款值表示没有退款。订单和订单明细按 `order_id` 关联，明细和商品按 `sku` 关联，订单和用户按 `customer_id` 关联。

## 2. 在自己的电脑上跑一遍

用文件资源管理器打开解压后的项目目录，确认能看到 `run_analysis.py`。在当前目录打开 PowerShell，按顺序运行以下命令。使用 Python 3.12 或更新版本可同时使用内置的 SQLite 命令行。

```powershell
python --version
python run_analysis.py
python -m sqlite3 results/analysis.sqlite "SELECT month, net_sales, orders, aov FROM monthly_sales ORDER BY month;"
```

第二条命令加载四份 CSV、运行 `sql` 下的三个脚本，并重建 `results` 下的数据库与结果文件。第三条命令读取数据库里的月度销售视图。你会看到 6 月结果 `('2025-06', 64784.25, 375, 172.76)`。数据已经随包提供。如需从头生成同一份模拟数据，在第二条命令之前运行 `python generate_data.py`。

### 怎么读这三个 SQL 文件

1. **`01_clean.sql` 清洗并确认有效订单。** 在 `ROW_NUMBER()` 中按 `line_id` 分组，版本号降序取第一条。2,861 行明细快照变成 2,794 条唯一明细。随后关联四表、排除取消订单，并按订单汇总净额。订单总净额大于零才算有效。
2. **`02_sales.sql` 算销售额并解释波动。** 按月汇总商品行净额，按订单编号去重计数。跨多个品类的订单可以计入各自品类，整体下按同一订单编号只计一次。品类筛选下，订单须至少有一条该品类的正净额明细才计入订单量。用 `LAG()` 找到上期值，分别算订单量变化和客单价变化的影响，再按销售品类和订单类型找主要来源。新客首单是用户的第一笔有效订单，其余归为老客订单。
3. **`03_retention.sql` 算首购后 30 天复购。** 每位用户保留最早的有效订单，同一天多笔有效订单时按 `order_id` 排序。首单跨品类时，按该订单中净额最高的品类归属，同额时按品类名稳定排序。用 `LEAD()` 找到首购之后的下一个有效购买日期。首购日加 30 天不晚于 7 月 15 日的用户进入分母，首购后第 1～30 天有有效订单的用户进入分子。总体率用汇总后的分子除以汇总后的分母。

### 亲手做两道题

**练习 A**　把下面查询中的月份改为 5 月，找出销售额下降最多的品类。解释为什么该品类的变化金额可能比全部品类合计更大。

```powershell
python -m sqlite3 results/analysis.sqlite "SELECT category, sales_change FROM category_drivers WHERE month = '2025-06' ORDER BY sales_change;"
```

**练习 B**　把下面查询的 `2025-06` 改成 `2025-05`，比较两个月的首购人数与符合观察条件的人数。回到 Excel 用这两个月的分子、分母分别复算。

```powershell
python -m sqlite3 results/analysis.sqlite "SELECT COUNT(*) AS first_users, SUM(eligible) AS eligible_users, SUM(repurchased) AS repeat_users FROM cohort_fact WHERE cohort_month = '2025-06';"
```

<details>
<summary>完成后核对答案</summary>

- 练习 A 中，5 月下降最多的是家居，减少 3,612.75 元。美妆和零食分别增加 2,108.25 元、2,011.50 元，抵消了部分下跌，整体下降 1,328.75 元。
- 练习 B 的 5 月是 181 位首购、181 位符合条件和 59 位复购，复购率 32.6%。6 月是 254 位首购、133 位符合条件和 45 位复购，复购率 33.8%。把 6 月的 254 错当分母会算出 17.7%。

</details>

## 3. 用 Power BI 打开和复刻

安装 Windows 版 [Power BI Desktop](https://learn.microsoft.com/zh-cn/power-bi/fundamentals/desktop-get-the-desktop)。打开解压目录中的 `powerbi/Ecommerce.pbip`，保留同目录的 `.Report` 和 `.SemanticModel` 文件夹。报告包括「销售概览」「销售环比拆解」「首购后 30 天复购」三页。数据嵌入模型，首次打开后若视觉对象为空，点击「主页 → 刷新」。若版本提示需要启用项目格式，按 [Microsoft Learn 的 PBIP 指引](https://learn.microsoft.com/zh-cn/power-bi/developer/projects/projects-overview) 操作。

项目的报表 JSON 已按微软公开架构校验。制作环境未安装 Power BI Desktop，原生报表的实际打开和渲染需要在安装后检查。浏览器版已经运行验证。

建议自己在新建的 Power BI 文件里复刻一页，走完整个操作链：

1. 「主页 → 获取数据 → 文本/CSV」，导入 `results/sales_fact.csv` 和 `results/cohort_fact.csv`，保留查询名称 `sales_fact` 和 `cohort_fact`。将 `month`、`cohort_month` 设为文本，`net_sales` 设为固定小数，`positive_line`、`eligible` 和 `repurchased` 设为整数。保留 `repurchased` 的空值。
2. 在「建模 → 新建度量值」逐项录入下面四个公式。把复购率格式设为百分比，保留一位小数。

```dax
净销售额 = SUM(sales_fact[net_sales])

有效订单量 = CALCULATE(DISTINCTCOUNT(sales_fact[order_id]), sales_fact[positive_line] = 1)

客单价 = DIVIDE([净销售额], [有效订单量])

30 天复购率 = DIVIDE(SUM(cohort_fact[repurchased]), SUM(cohort_fact[eligible]))
```

3. 给销售页放三张卡片和一张柱形图。卡片分别使用前三个度量值，柱形图以 `month` 为 X 轴、净销售额为 Y 轴。再为 `category` 和 `buyer_type` 各放一个切片器。清除筛选，核对合计净销售额 244,315.75 元和有效订单量 1,582。
4. 新建复购页，用 30 天复购率做卡片，用 `cohort_month` 做切片器。选择 6 月并核对 33.8%。之后再用 `first_category` 和复购率建立品类对比图。

修改 SQL 或数据后，可按顺序运行 `python run_analysis.py`、`python build_dashboard.py` 和 `python build_powerbi.py`。最后一条会重建随包提供的报表定义，在 Power BI Desktop 手工编辑过的版本请另存后再执行。

## 4. 用数据讲项目

- **销售变化。** 6 月净销售额从 44,498.25 元升至 64,784.25 元，环比增长 45.6%。订单量影响约 10,392.68 元，客单价影响约 9,893.32 元。家居品类净增 20,336.25 元，零食品类下降 2,839.25 元。新客首单贡献了 16,746.25 元增量。
- **复购表现。** 949 位符合观察条件的用户中有 321 位复购，总体复购率 33.8%。按首购品类看，零食为 50.4%（143/284），高于总体约 16.5 个百分点。数据由模拟规则产生，品类之间的差异可以用来提出运营假设，例如先对零食首购用户小范围测试补货提醒，再观察重复购买和退订率。

亲手复现后，可在简历如实写 **数据分析实践项目（模拟数据）**。一段可参考的项目业绩如下。

> 使用 SQL 清洗并分析模拟电商订单，汇总 1,582 笔有效销售订单，定位 6 月销售额环比增长 45.6% 的主要贡献品类。建立首购后 30 天复购口径，核算 949 位完整观察用户的总体复购率为 33.8%，并用 Excel 和交互看板复核结果。

面试时再用自己的话讲清两个取舍。第一，为什么订单量要按订单编号去重。第二，为什么 6 月复购率的分母是 133 而非 254。Power BI 操作完成后，可以补充你实际搭建的图表和切片器。
