# -*- coding: utf-8 -*-
"""
utils/helpers.py —— 通用小工具（V2.1.0）
------------------------------------------------------------------
数值解析、表头归一化、身份证解析、考试日期、年级与时期标注、等级与等级率。

年级口径（V2.1.0 起）：
  学生只有一个「年级」字段，写成「2023级」（= 初一入学年份），建档后不再变。
  某场考试的标注 = 用「年级 + 考试日期」现算，不落库：
      体测成绩  -> 初一时期 / 初二时期 / 初三时期
      日常考核  -> 初一上学期 / 初一下学期 ...
  学年以 9 月为界；超出初中三年（初一~初三）算不出来，导入时直接拦截。
"""
import os
import re
import sys
import subprocess
import datetime


# ==================== 数值 ====================
def safe_float(value):
    """把 Excel/文本里的成绩转成 float，无法转换返回 None。"""
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        try:
            return float(value)
        except (TypeError, ValueError):
            return None
    text = str(value).strip()
    if not text:
        return None
    text = text.replace("分", "").replace("秒", "").replace("米", "").replace("厘米", "")
    text = text.replace("次", "").replace("个", "").replace("千克", "").replace("kg", "")
    text = text.replace("cm", "").replace("m", "").replace("s", "")
    text = text.replace("’", "'").replace("′", "'").replace("”", '"')
    normalized = text.translate(str.maketrans("０１２３４５６７８９．－", "0123456789.-"))
    m = re.search(r"-?\d+(?:\.\d+)?", normalized)
    if not m:
        return None
    try:
        return float(m.group(0))
    except ValueError:
        return None


def fmt_num(value, digits=2):
    """数字美化显示：整数不带小数点，小数最多 digits 位且去掉末尾 0。"""
    num = safe_float(value)
    if num is None:
        return "" if value in (None, "") else str(value)
    if abs(num - round(num)) < 1e-9:
        return str(int(round(num)))
    return (("%." + str(digits) + "f") % num).rstrip("0").rstrip(".")


def fmt_avg(value):
    return "—" if value is None else "%.2f" % value


# ==================== 文本 ====================
def normalize_header(text) -> str:
    """表头归一化：去空白/全角空格/换行/星号/冒号，转小写。"""
    if text is None:
        return ""
    s = str(text).replace("\u3000", "").replace("\xa0", "")
    s = re.sub(r"\s+", "", s)
    s = s.replace("*", "").replace("：", "").replace(":", "")
    s = s.replace("（", "(").replace("）", ")")
    return s.strip().lower()


def clean_text(value) -> str:
    """单元格转干净文本：去空白、数字不带 .0。"""
    if value is None:
        return ""
    if isinstance(value, bool):
        return ""
    if isinstance(value, float):
        if abs(value - round(value)) < 1e-9:
            return str(int(round(value)))
        return ("%.4f" % value).rstrip("0").rstrip(".")
    return str(value).strip()


def normalize_gender(value) -> str:
    text = clean_text(value)
    if not text:
        return ""
    low = text.lower()
    if text in ("男", "男生") or low in ("m", "male", "1"):
        return "男"
    if text in ("女", "女生") or low in ("f", "female", "0", "2"):
        return "女"
    if "男" in text:
        return "男"
    if "女" in text:
        return "女"
    return text


def normalize_id_card(value) -> str:
    return clean_text(value).upper().replace(" ", "")


def gender_from_id_card(id_card: str) -> str:
    card = normalize_id_card(id_card)
    if len(card) == 18 and card[:17].isdigit():
        return "男" if int(card[16]) % 2 == 1 else "女"
    if len(card) == 15 and card.isdigit():
        return "男" if int(card[14]) % 2 == 1 else "女"
    return ""


# ==================== 身份证校验（V2.2.0 严格版） ====================
ID_WEIGHTS = [7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2]
ID_CHECK_CODES = "10X98765432"
FORCE_KEYWORD = "强行注册"


def check_id_card(id_card, gender="") -> str:
    """
    严格校验 18 位身份证号，返回错误信息（空字符串表示通过）。
    规则：18 位（不支持 15 位）→ 前 17 位数字 → 末位数字或 X → 出生日期合法
          → 校验码（GB 11643 模 11）→ 第 17 位与性别一致（给了性别才校验）。
    """
    card = normalize_id_card(id_card)
    if not card:
        return ""
    if len(card) != 18:
        return "身份证号应为 18 位（当前 %d 位），不支持 15 位老身份证" % len(card)
    if not card[:17].isdigit():
        return "身份证号前 17 位必须是数字"
    if not (card[17].isdigit() or card[17] == "X"):
        return "身份证号末位只能是数字或 X"

    birth = card[6:14]
    try:
        year = int(birth[:4])
        month = int(birth[4:6])
        day = int(birth[6:8])
        datetime.date(year, month, day)
    except (ValueError, TypeError):
        return "身份证号中的出生日期不合法（%s）" % birth
    if not (1900 <= year <= datetime.date.today().year):
        return "身份证号中的出生年份不合理（%d）" % year

    total = sum(int(card[i]) * ID_WEIGHTS[i] for i in range(17))
    expect = ID_CHECK_CODES[total % 11]
    if card[17] != expect:
        return "身份证号校验码错误（应为 %s，实际为 %s）" % (expect, card[17])

    if gender:
        from_card = gender_from_id_card(card)
        want = normalize_gender(gender)
        if from_card and want and from_card != want:
            return "身份证号与性别不一致（身份证为%s，表中为%s）" % (from_card, want)
    return ""


# 免考栏里的“未参加考试”标记：休学 / 转学（这两类算缺这项成绩）
ABSENT_KEYWORDS = ("休学", "转学")


def _exempt_text(text) -> str:
    """免考栏归一化：去空格（含全角），便于关键词匹配。"""
    return clean_text(text).replace(" ", "").replace("\u3000", "")


def is_absent_exempt(text) -> bool:
    """免考栏是否为 休学 / 转学（这两类学生该期没有成绩）。"""
    value = _exempt_text(text)
    return any(k in value for k in ABSENT_KEYWORDS)


def exempt_type(text) -> str:
    """把免考栏归类成：休学 / 转学 / 残疾免考 / 免考 / 其他。"""
    value = _exempt_text(text)
    if not value:
        return ""
    if "休学" in value:
        return "休学"
    if "转学" in value:
        return "转学"
    if "残" in value:
        return "残疾免考"
    if "免" in value:
        return "免考"
    return "其他"


def is_valid_id_card(id_card, gender="") -> bool:
    return check_id_card(id_card, gender) == ""


def normalize_student_fields(data) -> dict:
    """把一条学生信息归一化（姓名去空格、身份证大写、性别/年级标准化）。"""
    return {
        "test_no": clean_text(data.get("test_no")),
        "name": clean_text(data.get("name")).replace(" ", ""),
        "id_card": normalize_id_card(data.get("id_card")),
        "gender": normalize_gender(data.get("gender")),
        "class_name": clean_text(data.get("class_name")),
        "grade": normalize_grade(data.get("grade")),
        "school": clean_text(data.get("school")),
    }


def compare_student_fields(system_data, file_data, fields=None) -> list:
    """
    比对系统与文件的学生信息，返回 [(字段中文名, 系统值, 文件值)]。
    fields 缺省用 config.STUDENT_COMPARE_FIELDS（7 项）。
    """
    import config as _config
    fields = fields or _config.STUDENT_COMPARE_FIELDS
    a = normalize_student_fields(system_data or {})
    b = normalize_student_fields(file_data or {})
    diffs = []
    for f in fields:
        if a.get(f, "") != b.get(f, ""):
            diffs.append((_config.STUDENT_COMPARE_LABELS.get(f, f),
                          a.get(f, ""), b.get(f, "")))
    return diffs


def diff_text(diffs) -> str:
    """把比对结果拼成“班级（系统：A / 文件：B）”这种可读文案。"""
    return "；".join("%s（系统：%s / 文件：%s）" % (name, a or "空", b or "空")
                     for name, a, b in diffs)


def is_force_note(text) -> bool:
    """备注里出现「强行注册」四个字（忽略空格与全角）即视为强行注册。"""
    cleaned = clean_text(text).replace(" ", "").replace("\u3000", "")
    return FORCE_KEYWORD in cleaned


def mask_id_card(id_card: str) -> str:
    card = normalize_id_card(id_card)
    if len(card) < 10:
        return card
    return card[:6] + "*" * (len(card) - 10) + card[-4:]


def birth_from_id_card(id_card: str) -> str:
    card = normalize_id_card(id_card)
    try:
        if len(card) == 18:
            return "%s-%s-%s" % (card[6:10], card[10:12], card[12:14])
        if len(card) == 15:
            return "19%s-%s-%s" % (card[6:8], card[8:10], card[10:12])
    except Exception:
        return ""
    return ""


def age_from_id_card(id_card: str) -> str:
    birth = birth_from_id_card(id_card)
    if not birth:
        return ""
    try:
        y, m, d = [int(x) for x in birth.split("-")]
        today = datetime.date.today()
        return str(today.year - y - ((today.month, today.day) < (m, d)))
    except Exception:
        return ""


# ==================== 考试日期 ====================
def default_exam_date() -> str:
    today = datetime.date.today()
    return "%04d-%02d" % (today.year, today.month)


def parse_exam_date(value) -> str:
    """各种写法 -> YYYY-MM；支持 2026-06、2026/6、2026年6月、202606、datetime。"""
    if value is None or value == "":
        return ""
    if isinstance(value, (datetime.date, datetime.datetime)):
        return "%04d-%02d" % (value.year, value.month)
    text = str(value).strip()
    if not text:
        return ""
    normalized = text.translate(str.maketrans("０１２３４５６７８９．／", "0123456789./"))
    m = re.search(r"(\d{4})\s*[-/.年]\s*(\d{1,2})", normalized)
    if m:
        year, month = int(m.group(1)), int(m.group(2))
        if 1 <= month <= 12 and 1990 <= year <= 2100:
            return "%04d-%02d" % (year, month)
    m = re.match(r"^(\d{4})(\d{2})$", normalized)
    if m:
        year, month = int(m.group(1)), int(m.group(2))
        if 1 <= month <= 12:
            return "%04d-%02d" % (year, month)
    return ""


def is_valid_exam_date(text: str) -> bool:
    text = (text or "").strip()
    if not re.match(r"^\d{4}-\d{2}$", text):
        return False
    year, month = int(text[:4]), int(text[5:])
    return 1990 <= year <= 2100 and 1 <= month <= 12


def format_exam_date(text) -> str:
    """YYYY-MM -> 2026年6月。"""
    text = parse_exam_date(text) or (text or "")
    if re.match(r"^\d{4}-\d{2}$", text):
        return "%d年%d月" % (int(text[:4]), int(text[5:]))
    return text or "—"


def exam_year_of(text) -> int:
    text = parse_exam_date(text)
    return int(text[:4]) if text else 0


def academic_year_start(exam_date) -> int:
    """考试日期所在学年的起始年份（9 月为新学年开始）。"""
    text = parse_exam_date(exam_date)
    if not text:
        return grade_year(exam_date)     # 只给年份时按该年 9 月算
    year, month = int(text[:4]), int(text[5:])
    return year if month >= 9 else year - 1


# ==================== 年级 / 时期 ====================
def normalize_grade(value) -> str:
    """
    统一成「2023级」。
    接受：2023级、2023 级、2023、2023年入学；无法识别返回空串。
    「2023届」（毕业年）含义不同，不识别，避免标错。
    """
    text = clean_text(value)
    if not text or "届" in text:
        return ""
    normalized = text.translate(str.maketrans("０１２３４５６７８９", "0123456789"))
    m = re.search(r"(20\d{2}|19\d{2})", normalized)
    if not m:
        return ""
    year = int(m.group(1))
    if 2000 <= year <= 2100:
        return "%d级" % year
    return ""


def grade_year(value) -> int:
    """「2023级」-> 2023；识别不到返回 0。"""
    text = normalize_grade(value)
    return int(text[:4]) if text else 0


def grade_display(value) -> str:
    """「2023级」->「2023级」；空值 ->「—」。"""
    return normalize_grade(value) or "—"


def guess_grade_from_test_no(test_no) -> str:
    """测试号前 4 位若是合理年份（如 20230101），当作年级。"""
    text = clean_text(test_no)
    m = re.match(r"^(20\d{2})", text)
    if m:
        year = int(m.group(1))
        if 2000 <= year <= 2100:
            return "%d级" % year
    return ""


def grade_range_text(grade) -> str:
    """「2023级」->「2023年9月—2026年8月」"""
    year = grade_year(grade)
    if not year:
        return ""
    return "%d年9月—%d年8月" % (year, year + 3)


def stage_state(grade, exam_date):
    """
    返回 (状态, 阶段)：
      ("ok", "初二")   正常
      ("unset", "")    学生没填年级
      ("out", "")      考试日期不在该生初中三年内（如该届已读高一）
    """
    year = grade_year(grade)
    if not year:
        return "unset", ""
    start = academic_year_start(exam_date)
    if not start:
        return "unset", ""
    idx = start - year + 1
    if idx < 1 or idx > 3:
        return "out", ""
    return "ok", {1: "初一", 2: "初二", 3: "初三"}[idx]


def stage_of(grade, exam_date) -> str:
    """年级 + 考试日期 -> 初一/初二/初三；超出初中三年或年级缺失返回空串。"""
    return stage_state(grade, exam_date)[1]


def period_label(stage) -> str:
    """体测成绩的标注：初一时期 / 初二时期 / 初三时期。"""
    stage = (stage or "").strip()
    return (stage + "时期") if stage else ""


def semester_of(exam_date) -> str:
    """3~8 月 = 下学期；9~12 月及次年 1~2 月 = 上学期。"""
    text = parse_exam_date(exam_date)
    if not text:
        return ""
    month = int(text[5:])
    return "下学期" if 3 <= month <= 8 else "上学期"


def stage_semester_label(grade, exam_date) -> str:
    """年级 + 考试日期 ->「初二上学期」（日常考核用）。"""
    stage = stage_of(grade, exam_date)
    semester = semester_of(exam_date)
    if not stage:
        return semester
    return stage + semester


# ==================== 等级 ====================
def grade_band(score) -> str:
    """总得分 -> 等级：90/80/60 分界。"""
    value = safe_float(score)
    if value is None:
        return ""
    if value >= 90:
        return "优秀"
    if value >= 80:
        return "良好"
    if value >= 60:
        return "及格"
    return "不及格"


def record_label(record) -> str:
    """考试时间显示：手动补录的显示「手动记录」。"""
    rec = dict(record or {})
    if str(rec.get("manual") or "0") in ("1", "true", "True"):
        return "手动记录"
    return format_exam_date(rec.get("exam_date"))


def rate_stats(scores) -> dict:
    """四项等级率 + 优良率（优秀+良好）+ 合格率（100%-不及格率）。"""
    counts = {"优秀": 0, "良好": 0, "及格": 0, "不及格": 0}
    total = 0
    for value in scores:
        band = grade_band(value)
        if not band:
            continue
        counts[band] += 1
        total += 1
    rates = {k: (counts[k] * 100.0 / total if total else 0.0) for k in counts}
    extra_counts = {"优良": counts["优秀"] + counts["良好"],
                    "合格": total - counts["不及格"]}
    extra = {
        "优良率": (extra_counts["优良"] * 100.0 / total if total else 0.0),
        "合格率": (extra_counts["合格"] * 100.0 / total if total else 0.0),
    }
    return {"total": total, "counts": counts, "rates": rates,
            "extra_counts": extra_counts, "extra": extra}


# ==================== 文件 / 系统 ====================
def open_in_explorer(path: str) -> None:
    """在资源管理器中打开文件所在目录（并尽量选中文件）。"""
    path = os.path.abspath(path)
    try:
        if os.path.isdir(path):
            os.startfile(path)  # noqa: 仅 Windows
        elif os.path.exists(path):
            subprocess.Popen(["explorer", "/select,", path])
        else:
            parent = os.path.dirname(path)
            if os.path.isdir(parent):
                os.startfile(parent)
    except Exception:
        pass


def unique_path(directory: str, filename: str) -> str:
    """生成不冲突的文件路径（重名自动加序号）。"""
    os.makedirs(directory, exist_ok=True)
    base, ext = os.path.splitext(filename)
    target = os.path.join(directory, filename)
    idx = 1
    while os.path.exists(target):
        target = os.path.join(directory, "%s(%d)%s" % (base, idx, ext))
        idx += 1
    return target


def timestamp(fmt="%Y%m%d_%H%M%S") -> str:
    return datetime.datetime.now().strftime(fmt)


def is_windows():
    return sys.platform.startswith("win")
