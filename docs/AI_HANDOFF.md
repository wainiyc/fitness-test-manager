# AI 接手文档 · 初中学生体测成绩管理系统

> **这份文档写给没有任何上下文的人（或 AI）。** 目标：30 分钟内能定位入口、跑起来、改对地方、验证没改坏。
> 如果你只有 5 分钟，读第 0 节和第 2 节就够了。
>
> 生成时间：2026-12-02 · 对应版本：**5.2.1** · 代码来源：原项目 `D:\Workbuddy\体测成绩管理系统` 逐字节迁移

---

## 0. 三十秒认知

这是一个 **Windows 单文件桌面程序**（不是网站、不是服务）：

```
.exe 启动 → 建/开本地加密 SQLite → 密码登录 → 十页侧边栏 → 导入 Excel → 出报表
```

- 用户是中学体育老师，一人管一个县或几所学校的初中体测成绩
- 没有服务端、没有账号体系、没有网络请求。所有数据都在程序同级的 `data/` 目录里
- 数据库是 **SQLCipher 整库加密**的 SQLite，密钥不来自用户密码，而是随机 32 字节 DEK，被密码「包装」后存在 `data/vault.json`
- 界面是 **tkinter 手绘**（ttk clam 主题 + Canvas 自绘卡片/侧栏/徽标），没有用 PySide/PyQt

**唯一必须先建立的概念**：这个系统的所有业务逻辑都围绕一个推算 ——
「学生年级（`2023级` = 入学年份）+ 考试日期（`2025-10`）→ 这场考试当时是初几（时期）」。
时期**不落库**（唯 `scores.stage` 在导入时固化一次，防止留级改变历史），每次显示现算。
理解这一点，其余代码都能顺下来。

---

## 1. 三条铁律（改代码前必读，违反会丢用户数据）

### 1.1 加密库与钥匙文件必须逐字兼容

```
data/data.db     SQLCipher 加密库，表名/列名/唯一约束不可改
data/vault.json  用登录密码与恢复码各包装一份 DEK，JSON 结构不可改
```

打开方式必须是：

```python
conn = sqlcipher3.dbapi2.connect(path)
conn.execute("PRAGMA key = \"x'%s'\"" % dek_hex)   # 先 key 再任何查询
```

DEK 解包参数：PBKDF2-HMAC-SHA256、200000 次迭代、`AAD = b"tice-vault-v1"`、AES-GCM。
改任何一个参数，**现有用户的数据全部打不开**。

> 相关代码：`utils/secure.py`（全套密钥体系）、`db.py` 的 `get_conn()` / `set_db_key()` / `migrate_to_encrypted()`

### 1.2 字段只能加不能改

老库升级靠 `ALTER TABLE ADD COLUMN` 补列，**不做重建**。已补过的列：

| 表 | 列 | 引入版本 | 用途 |
|---|---|---|---|
| students | `force_flag`, `force_reason` | 2.2.0 | 强行注册标记与原因 |
| scores | `stage` | 2.3.0 | 时期固化（导入时写死，防留级改历史） |
| scores | `remark` | 3.0.2 | 备注 |
| scores / daily_scores / skill_scores | `manual` | 5.2.0 | 手动补录标记，1 = 不是导入来的 |

改列名 = 老库读不出。加列请在 `db.init_db()` 里按现有模式追加，并同步 `db.TABLES` 迁移清单。

> **踩过的坑**：加密迁移的表清单 `db.TABLES` 曾漏掉 `skill_scores`，导致迁移后专项技能数据凭空消失。

### 1.3 界面可以重做，语义不能改

- 年级只认 `2023级` / `2023`；写 `初一` 判为异常；`2023届` 不识别
- 考试日期只认 `YYYY-MM`
- 学期：3–8 月 = 下学期；9–12 月及次年 1–2 月 = 上学期
- 学年起点是 **9 月**，不是 1 月
- 等级：≥90 优秀 / 80–89.9 良好 / 60–79.9 及格 / <60 不及格

改了这些，历史数据会被归到错误的时期，且**无法自动修复**。

---

## 2. 十分钟跑起来

### 2.1 环境

```bash
cd <repo>/src
pip install -r requirements.txt     # openpyxl / matplotlib / sqlcipher3_wheels / cryptography
python main.py
```

依赖只有 4 个，全部必需：

| 包 | 用途 | 缺了会怎样 |
|---|---|---|
| `openpyxl` | 导入导出 Excel | 导入导出按钮报错 |
| `matplotlib` | 统计图表 | 统计页画不出图 |
| `sqlcipher3_wheels` | 加密数据库 | 只能开明文库，加密库打不开 |
| `cryptography` | AES-GCM 包装 DEK | 启动即失败（`vault.json` 读写不了） |

首次运行会在 `src/` 下生成 `data/`（`data.db`、`vault.json`、`backup/`）、`导出报表/`。
默认登录密码 `123456`，首次登录会要求抄写恢复码。

### 2.2 期望看到什么

1. 登录页：左侧深蓝渐变品牌区，右侧白色登录卡（440×506）
2. 输 `123456` → 主界面：左侧深色侧栏 4 组 10 项，顶部白条显示 `v5.2.1` 胶囊
3. 工作台 4 张统计卡（学生数 / 成绩数 / 日常考核数 / 考试次数），初始全是 0

如果启动就崩，按顺序查：`cryptography` 装了吗 → `sqlcipher3` 装了吗 → `data/` 是否可写。

### 2.3 运行时自检（验证加密后端真的可用）

```bash
python main.py --selftest
# 或打包后：体测记录.exe --selftest
```

会在程序同级写 `自检结果.txt`，内容形如：

```
体测记录 自检结果
版本：5.2.1
SQLCipher：<sqlcipher 报出的版本号>
cryptography：可用（密钥包装成功）
恢复码：XXXX-XXXX-XXXX-XXXX-XXXX-XXXX
解锁：OK
加密写入：加密正常
明文头：False
普通工具：不可读（符合预期）
结果：全部通过
```

`明文头：False` 与 `普通工具：不可读` 是关键 —— 证明磁盘上真是密文。
自检会把 `DATA_DIR` 切到临时目录，**不会碰到真实数据**。

### 2.4 自动化自检

```bash
python tests/selfcheck.py
```

六场景静态检查（结构 / 引用可达 + 全量 `py_compile` / 归档一致 / 敏感排除 / 版本一致 / 文档完整）。
**它验证不了 GUI 行为**，见第 7 节。

---

## 3. 代码地图（从哪下手）

```
src/
├── main.py      530 行   入口。App(tk.Tk) 管登录/主界面切换；MainShell 管侧栏 + 页面缓存
├── config.py    301 行   常量集中营：版本号、路径、配色、23 个成绩字段、年级/学期规则
├── db.py       1312 行   唯一的数据访问层。建表/补列/迁移/CRUD/备份/统计
├── gen_icon.py  134 行   纯 Python 画 ico（不依赖 Pillow）
├── ui/
│   ├── widgets.py   1052 行  ★ 通用组件：主题、按钮、卡片、可排序表格、日期选择器、
│   │                          密码弹窗、进度框、异常导出。改界面效果先看这里
│   ├── students.py   598 行  学生管理 + 学生编辑弹窗 + 导入结果弹窗
│   ├── scores.py     687 行  三个页面合一个文件：体测导入 / 体测维护 / 成绩详情
│   ├── daily.py      461 行  日常参与情况考核
│   ├── skill.py      359 行  专项技能体测
│   ├── query.py      629 行  成绩查询（六段式，最复杂的一页）
│   ├── record_edit.py 287 行 补录/修改弹窗（体测/日常/专项三种）
│   ├── stats.py      415 行  统计分析（柱状图 + 趋势 + 等级率 + 环形图）
│   ├── reports.py    572 行  报表导出中心（9 张卡片，每卡独立筛选）
│   ├── settings.py   264 行  改密码 / 备份恢复 / 打开目录
│   ├── login.py      336 行  登录页（渐变、四种登录情形）
│   └── home.py       186 行  工作台
└── utils/
    ├── importer.py   828 行  ★ 四类导入：validate_*（全量校验）→ commit_*（事务入库）
    ├── exporter.py   961 行  ★ 九类报表 + 四类模板
    ├── helpers.py    507 行  ★ 纯函数：日期/年级/时期/学期/等级/身份证/姓名比对
    └── secure.py     192 行  密钥体系（vault.json、恢复码、二次密码哈希）
```

**找东西的捷径**

| 想改什么 | 去哪 |
|---|---|
| 版本号、窗口标题、颜色、字体 | `config.py` 顶部 |
| 「这场考试是初几」的算法 | `utils/helpers.py` 的 `stage_of()` / `academic_year_start()` |
| 学期怎么分 | `utils/helpers.py` 的 `semester_of()` |
| 等级线（90/80/60） | `config.RATE_RULES` + `helpers.grade_band()` |
| 导入时校验什么、报什么错 | `utils/importer.py` 的 `validate_*` |
| 报表列序、表头、合并单元格 | `utils/exporter.py` 的 `export_*` |
| 表格能不能排序、双击干什么 | `ui/widgets.py` 的 `DataTable` |
| 某个页面加个按钮 | 对应的 `ui/xxx.py`，布局多为 `pack` + `place`，注意别混用 |
| 数据库加一个查询 | `db.py` 末尾追加，别在 `ui/` 里写 SQL |

**分层约定（重要）**：`ui/` 里**没有一行 SQL**。所有数据访问走 `db.py`，所有纯计算走 `utils/helpers.py`。
改功能时保持这个分层，否则会退化成没法测的一坨。

---

## 4. 数据模型（5 张表）

```sql
students(id, test_no UNIQUE, name, id_card, gender, class_name, grade, school,
         force_flag, force_reason, created_at, updated_at)
-- grade 存 "2023级"；id_card 上有部分唯一索引（WHERE id_card <> ''）

scores(id, test_no, exam_date 'YYYY-MM', stage,
       exempt, total_score, total_level, height, weight, bmi, bmi_score,
       vital_capacity, vital_capacity_score, sit_reach, sit_reach_score,
       standing_jump, standing_jump_score, sit_up, sit_up_score,
       pull_up, pull_up_score, run_50m, run_50m_score,
       run_800m, run_800m_score, run_1000m, run_1000m_score,
       remark, manual, created_at, updated_at,
       UNIQUE(test_no, exam_date))

daily_scores(id, id_card, test_no, name, school, class_name, gender,
             exam_date, cohort, stage, semester, item, score, remark, manual,
             created_at, updated_at, UNIQUE(id_card, exam_date))

skill_scores(id, id_card UNIQUE, name, grade, exam_date, score, exempt, manual,
             created_at, updated_at)

settings(key, value)   -- password_hash / db_version / win_state / win_geometry / op_password
```

**派生字段（查询时算，不落库）**：`exam_label`（`2026年10月`）、`stage`（初一/初二/初三）、
`semester`（上学期/下学期）、`stage_sem`（`初二上学期`）、`level_band`（等级）、
`record_label`（`手动记录` 或 `2026年10月`）。

**一个学生的完整档案 = 9 项**（`config.ARCHIVE_ITEMS`，唯一数据源）：

```
体测 3 项：初一时期 / 初二时期 / 初三时期
日常 5 项：初一上 / 初一下 / 初二上 / 初二下 / 初三上
专项 1 项：初三下学期
```

「缺失成绩名单」就是拿这 9 项去比。新增一类成绩，改 `ARCHIVE_ITEMS` 一处即可，核查与导出会自动跟上。

**三处「有成绩」的口径不同，别混**

| 位置 | 判定 | 说明 |
|---|---|---|
| 缺失核查 `db._student_stage_sets` | `total_score` 非空 **或** `exempt` 非空 | 0 分算有；`休学`/`转学` 算缺失 |
| 统计「参测人数」`ui/stats.py` | `total_score` 非空 | 空分不计入，副标题会写「另 N 条空分未计入」 |
| 查询页一览 | 有记录就显示 | 空项留白，双击可补录 |

---

## 5. 三条主流程

### 5.1 导入体测成绩

```
选考试日期 → 选 Excel → importer.read_table()
   → _resolve_score_headers()   按别名表把中文表头映射成英文列
   → validate_scores()          逐行校验：学生存在？姓名一致？该时期是否已有成绩？
       ├─ valid     → 待写入
       ├─ conflict  → 同学期同日期已存在 → 弹窗问「覆盖 / 跳过」
       └─ errors    → 异常行，结束后立即弹保存框导出
   → commit_scores()            事务写入（overwrite 决定 INSERT 还是 UPDATE）
   → 刷新列表 + 计数
```

关键校验（`validate_scores`）：
- 按测试号或身份证号找学生，找不到 → 异常
- 文件里的姓名 / 身份证号与库中不一致 → 拦截（备注写明双方取值）
- `db.occupied_stages()` 返回该生各时期已有考试日期；同时期**不同日期** → 拦截并提示「该生初二已有成绩（2024年10月）」
- 「年级 + 考试日期」超出初中三年范围 → 拦截

### 5.2 补录成绩（手动记录）

查询页「成绩一览」里双击空行 → `ui/record_edit.py` → 保存时：
1. 需**二次密码**（不是登录密码）
2. 按「年级 + 时期」推算一个归档年月（`exam_date` 是唯一键的一部分，必须落一个值）
3. 写入时 `manual = 1`，界面和导出统一显示「手动记录」
4. 重新导入同一条真实成绩时，`manual` 被清回 0

### 5.3 登录的四种情形

`ui/login.py` 按磁盘状态分支：

| 状态 | 行为 |
|---|---|
| 有 `vault.json` + 加密库 | 正常登录（输密码 → 解 DEK → 开库） |
| 只有明文 `data.db` | 提示首次加密，迁移后弹恢复码 |
| 全新安装 | 默认密码 `123456` 登录 → 建库 → 强制加密 → 弹恢复码 |
| 有加密库但 `vault.json` 丢了 | 提示找不到密钥，允许用恢复码或放弃（**不破坏文件**） |

---

## 6. 已知坑（16 条，都是真踩过的）

改代码时如果遇到「明明写了却不生效」「显示成别的东西」，先对照这张表。

| # | 症状 | 根因 | 修法 |
|---|---|---|---|
| 1 | 加密迁移后专项技能数据消失 | 迁移表清单 `TABLES` 漏了 `skill_scores` | 清单必须与建表语句同步；迁移后校验各表行数 |
| 2 | 报表「年级」下拉显示成考试日期 | 筛选键改成 `grade_daily` 后用 `rsplit("_",1)[-1]` 取到卡片名 | 用 `split("_",1)[0]` 取基础项；`exam_daily` 单独判断 |
| 3 | 某张报表卡片的学校/年级筛选无效 | 多张卡共用同一筛选键，取值只读第一张卡的 var | 每卡独立键 `school_<card>` |
| 4 | 未选考试导出缺考名单 → 全校都缺考 | `NOT EXISTS` 只在有 `exam_date` 时拼入，空值退化为查全部 | `if not exam_date: return []` + 导出前确认 |
| 5 | 统计「参测人数」虚高 | 用 `len(rows)`，含空分记录 | 只数总得分非空的，并标注空分条数 |
| 6 | 日常考核备注多学期都写「缺考」，导出只剩一个 | 备注合并时去重了 | 不去重，每学期带前缀：`初一上：缺考；初二上：缺考` |
| 7 | 日常考核选年级仍导出全部 | 拿 `2023级` 跟 `初一/初二/初三` 比，永远为空 | `export_daily` 增加 `grade` 参数并按其过滤 |
| 8 | 补录保存被拦，提示「时间不一致」 | 校验写 `stage + semester`，体测的 `semester` 为空而 `semester_of()` 恒有值 | 体测只比 `stage`；日常才比 `stage + semester` |
| 9 | 报 `Row object has no attribute get` | `sqlite3.Row` 不是 dict | 用下标取，或先 `dict(row)` |
| 10 | 加密库用普通工具打开报 `file is not a database` | 正常现象（未 `PRAGMA key`） | 提示文案不要写成「数据库损坏」 |
| 11 | 登录页圆点与文字不齐 | `create_text(anchor="w")` 垂直居中，圆点画在 `y+6~y+12` | 圆点改 `y-3~y+3` |
| 12 | 登录卡片文字被裁 | `wraplength` 大于色块可用宽度 | 先算块内宽度，再定 wraplength |
| 13 | 页面换页后顶部条被覆盖 | 状态条在页面 pack 之后才创建 | 状态条必须在任何页面 pack 之前创建 |
| 14 | 手改登录密码后，旧 `vault.json` 副本仍能解密 | 改密码只重包装 DEK，DEK 不变（设计取舍） | 真要作废旧钥匙需「换密钥 + 重加密整库」，当前未提供 |
| 15 | 手动补录的记录在列表里显示成某个月 | `exam_date` 是唯一键，补录必须落一个年月 | 统一用 `helpers.record_label()` 显示「手动记录」 |
| 16 | 导出 Excel 打开提示「修复」 | 单元格有非法控制字符，或合并范围错 | 清理控制字符；`merge_cells(start_row=...)` 精确指定 |

**另外两条 tkinter / 打包的坑**（不在上表，但同样常见）：

- `pack_propagate(False)` 对 `grid` 子控件**无效**，要 `grid_propagate(False)`
- 环境里装了 PySide6 会让 PyInstaller 把 Qt 打进去，exe 从 46 MB 涨到 96 MB →
  `build.bat` 里已加 `--exclude-module PySide6/PySide2/PyQt5/PyQt6` 与 matplotlib qtagg 后端

---

## 7. 怎么验证没改坏

### 7.1 静态（可自动化，本文件已提供）

```bash
python tests/selfcheck.py        # 6/6 应为 PASS
```

### 7.2 运行时（需 GUI 环境 + 完整依赖）

**本仓库当前环境无法执行**（缺 tkinter、matplotlib、sqlcipher3、cryptography），
以下清单标注为**待确认**，请在具备依赖的 Windows 机器上逐条跑：

| 场景 | 步骤 | 期望 |
|---|---|---|
| 冷启动 | 删掉 `data/` 后运行 | 建库、加密、弹恢复码、默认密码可登录 |
| 加密有效性 | 用 DB Browser 打开 `data/data.db` | 打不开（`file is not a database`） |
| 学生导入 | 导入 7 列齐全名单 | 成功；缺列进异常表 |
| 身份证 | 输入校验码错误的号码 | 被拦；勾「强行注册」可放行 |
| 体测导入 | 同一学生导入 3 次不同学年考试 | 时期分别为初一 / 初二 / 初三 |
| 冲突 | 同考试日期重复导入 | 弹「覆盖 / 跳过」，两个分支都生效 |
| 手动记录 | 查询页双击空项补录 | 需二次密码；保存后显示「手动记录」 |
| 缺失核查 | 只导入 2 次体测 → 导出缺失名单 | 只列出缺的那一项 |
| 中考报表 | 数据齐全时导出 | 合计 = 3 体测 + 专项 + 5 日常；任缺留空 |
| 备份恢复 | 备份 → 改数据 → 恢复 | 数据回到备份点 |
| 打包 | `build.bat` | 生成 `dist/体测记录.exe`；`--selftest` 全绿 |

### 7.3 交付前的完整性底线

1. `config.APP_VERSION` 改了吗 → 顶部状态条的胶囊号会跟着变
2. `CHANGELOG.md` 加条目了吗
3. `docs/版本总览.md` 加一行了吗
4. `python tests/selfcheck.py --archive <新版本>` 归档了吗

---

## 8. 版本与归档约定

- 版本号在 `config.APP_VERSION`，界面顶部、窗口标题、`--selftest` 输出都读它，**只改这一处**
- 归档在 `releases/v<版本>/`：`source/`（`src/` 快照）+ `docs/`（文档快照）+ `CHANGELOG.md` + `功能说明.md` + `SHA256SUMS.txt`
- `python tests/selfcheck.py --archive <版本>` 幂等：目录已存在则 exit 1 拒绝覆盖
- 历史版本的版本更新说明在 `docs/历史版本/V*.md`（29 份，原样迁自原项目 `versions/`）

---

## 9. 交付物与边界

**在仓库里的**：源码、文档、导入模板、空 Excel 模板、自检脚本、版本快照。
**不在仓库里的**（`.gitignore` 排除，仅本地保留）：`dist/*.exe`（59 MB）、`data/`（含真实学生身份证号）、`__pycache__/`、`导出报表/`。

**明确的已知限制**（不是 bug，是设计取舍）：

- 单机单用户，**没有并发控制**。同一份 `data/` 不要两台电脑同时开
- 改登录密码不换 DEK，因此旧 `vault.json` 副本仍可解密（见坑 14）
- 手动记录必须落一个年月，因此在「按月份分组」的视图里会出现在某个批次下（见坑 15）
- 恢复码只在首次加密时出现一次，程序内可重新生成，但**丢了且忘密码就只能回到备份库**
- 报表页 9 张卡片的筛选互不影响，这是刻意设计（见坑 3）

---

## 10. 如果只有半小时

1. 读第 0 节（三十秒认知）+ 第 1 节三条铁律
2. `pip install -r src/requirements.txt && python src/main.py`，看到登录页
3. 打开 `config.py`，认一下 `APP_VERSION` / `COLORS` / `SCORE_FIELDS` / `ARCHIVE_ITEMS`
4. 打开 `helpers.py` 的 `stage_of()`，理解「年级 + 考试日期 → 时期」
5. 打开 `db.py` 的 `init_db()`，看表结构与补列
6. `python tests/selfcheck.py`，确认 6/6
7. 要动界面就去 `ui/widgets.py`；要动业务就去 `utils/`；要动数据就去 `db.py`

更细的逐字段规格在 [`程序重建规格说明书.md`](程序重建规格说明书.md)（1081 行，含表结构逐字段、
加密参数、10 个页面规格、导入导出规则、视觉规范、验收清单、附录自检脚本与线框）。
