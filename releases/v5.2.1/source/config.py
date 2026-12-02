# -*- coding: utf-8 -*-
"""
config.py —— 全局配置（V5.2.1）
------------------------------------------------------------------
统一管理：运行目录、数据目录、主题配色、成绩字段映射、年级/学期判定规则。

V1.5.0 变更：
  * data.db 移入 <程序目录>/data/，备份放 <程序目录>/data/backup/，避免与 exe 混放误删
  * 成绩的"学年"改为"考试日期"（年月，如 2026-10，界面显示"2026年10月"）
  * 学生增加"学级"（入学年份，如 2026级），用于推算某次考试属于初一/初二/初三
  * 新增"日常参与情况考核成绩"（daily_scores）
"""
import os
import sys

# ==================== 基本信息 ====================
APP_NAME = "体测记录"
APP_TITLE = "初中学生体测成绩管理系统"
APP_VERSION = "5.2.1"

# 加密迁移完成后，是否保留明文备份（保留会削弱加密意义，默认删除）
KEEP_PLAINTEXT_BACKUP = False
APP_SUBTITLE = "Student Physical Fitness Test Manager"

DEFAULT_PASSWORD = "123456"
MAX_BACKUP_FILES = 60


# ==================== 路径 ====================
def _app_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


APP_DIR = _app_dir()

# 数据单独放一个文件夹，避免和 exe 混在一起被误删
DATA_DIR = os.path.join(APP_DIR, "data")
DB_PATH = os.path.join(DATA_DIR, "data.db")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")

EXPORT_DIR = os.path.join(APP_DIR, "导出报表")
TEMPLATE_DIR = os.path.join(APP_DIR, "导入模板")

# V1.0 旧位置（启动时自动迁移到 data/ 内）
LEGACY_DB_PATH = os.path.join(APP_DIR, "data.db")
LEGACY_BACKUP_DIR = os.path.join(APP_DIR, "backup")


def ensure_dirs() -> None:
    for d in (DATA_DIR, BACKUP_DIR, EXPORT_DIR, TEMPLATE_DIR):
        try:
            os.makedirs(d, exist_ok=True)
        except OSError:
            pass


# ==================== 年级 / 学期规则 ====================
# 学级 = 入学年份（初一入学那年）。学年以 9 月为界：
#   所属年级序号 = 考试所在学年起始年 - 学级年份 + 1
#   例：2025级 2025-09 ~ 2026-08 -> 初一；2025级 2026-09 ~ 2027-08 -> 初二
# 体测成绩标注“初一时期/初二时期/初三时期”；日常考核标注“初一上学期/初一下学期”
GRADE_NAMES = {1: "初一", 2: "初二", 3: "初三"}
GRADE_ORDER = ["初一", "初二", "初三"]

# 学期判定：3~8 月为下学期，9~12 月及次年 1~2 月为上学期
SEMESTER_LOWER = "下学期"   # 3,4,5,6,7,8
SEMESTER_UPPER = "上学期"   # 9,10,11,12,1,2
SCHOOL_YEAR_START_MONTH = 9

# 成绩等级（按总得分）：90 及以上优秀，80~89.9 良好，60~79.9 及格，其余不及格
RATE_RULES = [
    ("优秀", 90.0, None),
    ("良好", 80.0, 90.0),
    ("及格", 60.0, 80.0),
    ("不及格", None, 60.0),
]
RATE_LEVELS = ["优秀", "良好", "及格", "不及格"]


# ==================== 主题配色 ====================
COLORS = {
    "bg": "#F2F5FA",
    "card": "#FFFFFF",
    "card_alt": "#F7F9FD",
    "sidebar": "#16203A",
    "sidebar_hover": "#22304F",
    "sidebar_active": "#2C6BED",
    "sidebar_text": "#C7D2E5",
    "primary": "#2C6BED",
    "primary_dark": "#1E52C4",
    "primary_light": "#E8F0FF",
    "accent": "#00B894",
    "success": "#0FA958",
    "warning": "#F2A33C",
    "danger": "#E5484D",
    "text": "#1E293B",
    "text_sub": "#5A6B85",
    "text_mute": "#94A3B8",
    "border": "#E2E8F2",
    "white": "#FFFFFF",
    "row_alt": "#F8FAFE",
    "select": "#DCE9FF",
}

CARD_TONES = {
    "blue": ("#E8F0FF", "#2C6BED"),
    "green": ("#E4F7EF", "#0FA958"),
    "orange": ("#FFF3E0", "#E58A0B"),
    "purple": ("#F0E9FF", "#7A5AF8"),
    "red": ("#FFEAEA", "#E5484D"),
    "teal": ("#E2F7F7", "#0F9B9B"),
    "gray": ("#EEF2F8", "#5A6B85"),
}

# 等级配色（优秀/良好/及格/不及格）
LEVEL_TONES = {
    "优秀": ("#E4F7EF", "#0FA958"),
    "良好": ("#E8F0FF", "#2C6BED"),
    "及格": ("#FFF3E0", "#E58A0B"),
    "不及格": ("#FFEAEA", "#E5484D"),
}

FONT_FAMILY = "Microsoft YaHei UI"


def font(size=10, bold=False, family=None):
    fam = family or FONT_FAMILY
    return (fam, size, "bold") if bold else (fam, size)


# ==================== 成绩字段定义 ====================
# (数据库英文列名, 中文表头, 是否参与统计)
SCORE_FIELDS = [
    ("exempt",                 "免考",           False),
    ("total_score",            "总得分",         True),
    ("total_level",            "总分评价",       False),
    ("height",                 "身高",           False),
    ("weight",                 "体重",           False),
    ("bmi",                    "身高体重",       True),
    ("bmi_score",              "身高体重得分",   True),
    ("vital_capacity",         "肺活量",         True),
    ("vital_capacity_score",   "肺活量得分",     True),
    ("sit_reach",              "坐位体前屈",     True),
    ("sit_reach_score",        "坐位体前屈得分", True),
    ("standing_jump",          "立定跳远",       True),
    ("standing_jump_score",    "立定跳远得分",   True),
    ("sit_up",                 "仰卧起坐",       True),
    ("sit_up_score",           "仰卧起坐得分",   True),
    ("pull_up",                "引体向上",       True),
    ("pull_up_score",          "引体向上得分",   True),
    ("run_50m",                "50米跑",         True),
    ("run_50m_score",          "50米跑得分",     True),
    ("run_800m",               "800米跑",        True),
    ("run_800m_score",         "800米跑得分",   True),
    ("run_1000m",              "1000米跑",       True),
    ("run_1000m_score",        "1000米跑得分",   True),
    ("remark",                 "备注",           False),
]

EXEMPT_FIELD = "exempt"
SCORE_COLUMNS = [f[0] for f in SCORE_FIELDS]
SCORE_HEADERS = [f[1] for f in SCORE_FIELDS]
SCORE_HEADER_TO_COLUMN = {f[1]: f[0] for f in SCORE_FIELDS}
SCORE_COLUMN_TO_HEADER = {f[0]: f[1] for f in SCORE_FIELDS}
REMARK_FIELD = "remark"
# 编辑弹窗字段顺序：免考、备注依次放到最后
EDIT_FIELDS = ([(c, h) for c, h, _ in SCORE_FIELDS
                if c not in (EXEMPT_FIELD, REMARK_FIELD)] +
               [(EXEMPT_FIELD, "免考"), (REMARK_FIELD, "备注")])

# ==================== 专项技能体测（V4.1.0） ====================
# 每个学生整个初中只有一条记录，考试时间在初三下学期
SKILL_SCORE_LABEL = "专项技能体测得分"
SKILL_FIELDS = [
    ("id_card", "身份证号"),
    ("name", "姓名"),
    ("grade", "年级"),
    ("score", SKILL_SCORE_LABEL),
    ("exempt", "免考"),
]
SKILL_HEADERS = [h for _, h in SKILL_FIELDS]
SKILL_HEADER_ALIASES = {
    "id_card": ["身份证号", "身份证", "身份证号码", "证件号"],
    "name": ["姓名", "学生姓名"],
    "grade": ["年级", "所在年级", "学级"],
    "score": ["专项技能体测得分", "专项技能体测成绩", "专项技能得分", "专项技能",
              "技能体测得分", "技能得分", "得分", "成绩"],
    "exempt": ["免考", "免试", "免考情况", "免考类型", "备注"],
}
# 专项技能的免考只有三种（不算休学/转学）
SKILL_EXEMPT_OPTIONS = ["", "免试", "缺考", "残疾"]

# 参与平均分统计的项目
STAT_ITEMS = [
    ("bmi_score",            "身高体重"),
    ("vital_capacity_score", "肺活量"),
    ("sit_reach_score",      "坐位体前屈"),
    ("standing_jump_score",  "立定跳远"),
    ("sit_up_score",         "仰卧起坐"),
    ("pull_up_score",        "引体向上"),
    ("run_50m_score",        "50米跑"),
    ("run_800m_score",       "800米跑"),
    ("run_1000m_score",      "1000米跑"),
]

# 学生表字段
STUDENT_FIELDS = [
    ("test_no",    "测试号"),
    ("name",       "姓名"),
    ("id_card",    "身份证号"),
    ("gender",     "性别"),
    ("class_name", "班级"),
    ("grade",      "年级"),
    ("school",     "学校"),
]

GENDERS = ["男", "女"]

# 体测「免考」栏常用取值（可下拉选择，也可手工填其它说明）
# 休学 / 转学 属于“该期没有成绩”，缺失成绩核查时会算作缺失
EXEMPT_OPTIONS = ["", "免考", "残疾免考", "休学", "转学"]

# 学生信息比对的 7 项（导入、名单核查、覆盖更新共用）
STUDENT_COMPARE_FIELDS = ["test_no", "name", "id_card", "gender",
                          "class_name", "grade", "school"]
STUDENT_COMPARE_LABELS = {
    "test_no": "测试号", "name": "姓名", "id_card": "身份证号", "gender": "性别",
    "class_name": "班级", "grade": "年级", "school": "学校",
}

STUDENT_HEADER_ALIASES = {
    "test_no":    ["测试号", "测试编号", "测试码", "考号", "准考证号", "学号", "编号"],
    "name":       ["姓名", "学生姓名", "名字", "学生"],
    "id_card":    ["身份证号", "身份证", "身份证号码", "证件号", "证件号码", "公民身份号码"],
    "gender":     ["性别"],
    "class_name": ["班级", "班", "所在班级", "班级名称"],
    "grade":      ["年级", "所在年级", "级部", "学级", "入学年份", "入学年"],
    "school":     ["学校", "学校名称", "校区", "所属学校", "学校/校区"],
    # 仅学生导入使用：备注里出现「强行注册」即可跳过身份证校验
    "force_note": ["备注", "说明", "导入备注", "备注说明"],
}

SCORE_EXTRA_ALIASES = {
    "test_no":     ["测试号", "测试编号", "考号", "学号", "编号"],
    "id_card":     ["身份证号", "身份证", "身份证号码", "证件号"],
    "name":        ["姓名", "学生姓名"],
    "school":      ["学校", "学校名称", "校区"],
    "grade":       ["年级"],
    "class_name":  ["班级", "班"],
    "exam_date":   ["考试日期", "考试时间", "测试日期", "考试年月", "日期", "学年"],
    "total_score": ["总得分", "总分", "总成绩", "合计得分"],
    "total_level": ["总分评价", "等级", "评价", "总分等级"],
    "exempt":      ["免考", "免试", "免考项目", "备注"],
}

# ==================== 日常参与情况考核 ====================
DAILY_FIELDS = [
    ("school", "学校"),
    ("class_name", "班级"),
    ("id_card", "身份证号"),
    ("name", "姓名"),
    ("gender", "性别"),
    ("grade", "年级"),
    ("score", "日常参与情况考核成绩"),
    ("remark", "备注"),
]

DAILY_HEADER_ALIASES = {
    "school":     ["学校", "学校名称", "校区"],
    "class_name": ["班级", "班", "所在班级"],
    "id_card":    ["身份证号", "身份证", "身份证号码", "证件号", "证件号码"],
    "name":       ["姓名", "学生姓名"],
    "gender":     ["性别"],
    "grade":      ["年级", "所在年级", "学级", "入学年份"],
    "score":      ["日常参与情况考核成绩", "日常参与情况考核", "日常考核成绩", "日常考核",
                   "成绩", "得分", "分数", "考核成绩"],
    "remark":     ["备注", "说明", "情况说明"],
}
DAILY_SCORE_LABEL = "日常参与情况考核成绩"

# ==================== 完整成绩档案应包含的项目（V2.1.2） ====================
# 三次体测（初一/初二/初三时期）+ 五次日常考核（初一上/下、初二上/下、初三上）
# kind: sport = 体测成绩；daily = 日常考核成绩
#   sport 用 stage 匹配（初X时期）；daily 用 stage + semester 匹配（初X上/下学期）
ARCHIVE_ITEMS = []
for _stage in GRADE_ORDER:
    ARCHIVE_ITEMS.append({"key": "sport:%s" % _stage, "kind": "sport",
                          "stage": _stage, "semester": "",
                          "type": "体测成绩", "label": "%s时期" % _stage})
# 日常考核共 5 次：初一上、初一下、初二上、初二下、初三上
DAILY_ARCHIVE_TERMS = [("初一", "上学期"), ("初一", "下学期"), ("初二", "上学期"),
                       ("初二", "下学期"), ("初三", "上学期")]
for _stage, _sem in DAILY_ARCHIVE_TERMS:
    ARCHIVE_ITEMS.append({"key": "daily:%s%s" % (_stage, _sem), "kind": "daily",
                          "stage": _stage, "semester": _sem,
                          "type": "日常考核", "label": "%s%s" % (_stage, _sem)})
ARCHIVE_ITEMS.append({"key": "skill", "kind": "skill", "stage": "初三",
                      "semester": "下学期", "type": "专项技能",
                      "label": "专项技能体测"})
