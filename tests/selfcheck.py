# -*- coding: utf-8 -*-
"""
tests/selfcheck.py —— 六场景静态自检
==================================================================
S1 结构完整：必需文件与目录存在
S2 引用可达：全部 .py 可编译 + 本地模块导入可解析 + 资源文件存在
S3 归档一致：releases/v<版本>/source 与 src 逐字节一致，docs 同理
S4 敏感排除：无 exe / 数据库 / 密钥入库，无硬编码绝对路径与真实凭据
S5 版本一致：config.APP_VERSION 与 README / CHANGELOG / 版本总览 / 归档目录一致
S6 文档与归档完整：文档齐备、历史版本数量、归档目录结构与 SHA256SUMS 可校验

用法：
    python tests/selfcheck.py                  # 跑全部检查
    python tests/selfcheck.py --archive 5.2.1  # 归档当前版本（幂等）
    python tests/selfcheck.py -v               # 显示通过项的细节

注意：这是**静态**自检，验证不了 GUI 行为。
运行时的验证清单见 docs/AI_HANDOFF.md 第 7.2 节。
"""
from __future__ import annotations

import ast
import hashlib
import io
import os
import re
import shutil
import sys

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
DOCS = os.path.join(ROOT, "docs")
RELEASES = os.path.join(ROOT, "releases")
HIST = os.path.join(DOCS, "历史版本")

VERBOSE = "-v" in sys.argv

# ---------------------------------------------------------------- 基础设施

PASSED = 0
FAILED = 0
WARNED = 0
DETAILS: list[str] = []


def ok(msg: str) -> None:
    global PASSED
    PASSED += 1
    DETAILS.append("  ok   " + msg)


def fail(msg: str) -> None:
    global FAILED
    FAILED += 1
    DETAILS.append("  FAIL " + msg)


def warn(msg: str) -> None:
    global WARNED
    WARNED += 1
    DETAILS.append("  warn " + msg)


def check(cond: bool, msg: str, detail: str = "") -> bool:
    if cond:
        ok(msg)
    else:
        fail(msg + ("：" + detail if detail else ""))
    return bool(cond)


def read(path: str) -> str:
    with io.open(path, encoding="utf-8", errors="replace") as fp:
        return fp.read()


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fp:
        for chunk in iter(lambda: fp.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def walk_files(base: str, skip_dirs=()) -> list[str]:
    out = []
    for dp, dn, fn in os.walk(base):
        dn[:] = [d for d in dn if d not in skip_dirs]
        for f in fn:
            out.append(os.path.join(dp, f))
    return sorted(out)


def rel(path: str, base: str = ROOT) -> str:
    return os.path.relpath(path, base).replace("\\", "/")


def app_version() -> str:
    """从 src/config.py 里读 APP_VERSION（不 import，避免触发依赖）。"""
    text = read(os.path.join(SRC, "config.py"))
    m = re.search(r'^APP_VERSION\s*=\s*["\']([^"\']+)["\']', text, re.M)
    return m.group(1) if m else ""


# ---------------------------------------------------------------- S1 结构

REQUIRED_FILES = [
    "README.md",
    "CHANGELOG.md",
    ".gitignore",
    ".gitattributes",
    "src/main.py",
    "src/db.py",
    "src/config.py",
    "src/gen_icon.py",
    "src/build.bat",
    "src/requirements.txt",
    "src/assets/icon.ico",
    "src/assets/icon.png",
    "docs/AI_HANDOFF.md",
    "docs/开发文档.md",
    "docs/打包与分发.md",
    "docs/使用说明.md",
    "docs/版本总览.md",
    "docs/程序重建规格说明书.md",
    "tests/selfcheck.py",
]

REQUIRED_DIRS = ["src/ui", "src/utils", "src/assets", "src/导入模板", "docs/历史版本", "dist"]

EXPECTED_UI_MODULES = [
    "login", "home", "students", "scores", "daily", "skill",
    "query", "record_edit", "stats", "reports", "settings", "widgets",
]


def s1_structure() -> None:
    print("\n[S1] 结构完整")
    for f in REQUIRED_FILES:
        p = os.path.join(ROOT, f.replace("/", os.sep))
        check(os.path.isfile(p), "存在 %s" % f, "缺失")
    for d in REQUIRED_DIRS:
        p = os.path.join(ROOT, d.replace("/", os.sep))
        check(os.path.isdir(p), "存在 %s/" % d, "缺失")

    for m in EXPECTED_UI_MODULES:
        p = os.path.join(SRC, "ui", m + ".py")
        check(os.path.isfile(p), "ui/%s.py" % m, "缺失")

    for m in ("importer", "exporter", "helpers", "secure"):
        p = os.path.join(SRC, "utils", m + ".py")
        check(os.path.isfile(p), "utils/%s.py" % m, "缺失")

    tpl_dir = os.path.join(SRC, "导入模板")
    tpls = [f for f in os.listdir(tpl_dir) if f.lower().endswith(".xlsx")] if os.path.isdir(tpl_dir) else []
    check(len(tpls) == 4, "导入模板 有 4 个 xlsx", "实际 %d 个：%s" % (len(tpls), tpls))


# ---------------------------------------------------------------- S2 引用可达

RESOURCE_PATTERNS = [
    re.compile(r'["\']assets[/\\]([A-Za-z0-9_.\-]+)["\']'),
    re.compile(r'["\']assets["\'],\s*["\']([A-Za-z0-9_.\-]+)["\']'),
]


def local_modules() -> dict[str, str]:
    """src 下可被 import 的本地模块 → 路径（.py 文件或包目录）。"""
    mods: dict[str, str] = {}
    for f in os.listdir(SRC):
        if f.endswith(".py"):
            mods[f[:-3]] = os.path.join(SRC, f)
        pkg = os.path.join(SRC, f)
        if os.path.isdir(pkg) and os.path.isfile(os.path.join(pkg, "__init__.py")):
            mods[f] = pkg
            for g in os.listdir(pkg):
                if g.endswith(".py") and g != "__init__.py":
                    mods["%s.%s" % (f, g[:-3])] = os.path.join(pkg, g)
    return mods


_TOPLEVEL_CACHE: dict[str, set[str]] = {}


def top_level_names(path: str) -> set[str]:
    """模块（或包的 __init__）顶层定义的类/函数/变量名，用于校验 `from x import Y`。"""
    if path in _TOPLEVEL_CACHE:
        return _TOPLEVEL_CACHE[path]
    if os.path.isdir(path):
        path = os.path.join(path, "__init__.py")
    names: set[str] = set()
    try:
        tree = ast.parse(read(path))
    except (SyntaxError, OSError):
        _TOPLEVEL_CACHE[path] = names
        return names
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    names.add(t.id)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for a in node.names:
                names.add(a.asname or a.name.split(".")[0])
        elif isinstance(node, ast.Try):
            for sub in ast.walk(node):
                if isinstance(sub, (ast.FunctionDef, ast.ClassDef)):
                    names.add(sub.name)
    _TOPLEVEL_CACHE[path] = names
    return names


def s2_references() -> None:
    print("\n[S2] 引用可达")
    py_files = walk_files(SRC, skip_dirs={"__pycache__"})
    py_files = [p for p in py_files if p.endswith(".py")]
    check(len(py_files) >= 20, "源文件数量合理（%d 个 .py）" % len(py_files))

    # 1) 全部可编译（在内存里 compile，不产生 __pycache__）
    bad = []
    for p in py_files:
        try:
            compile(read(p), p, "exec")
        except SyntaxError as exc:
            bad.append("%s:%s %s" % (rel(p), exc.lineno, exc.msg))
    check(not bad, "全部 %d 个 .py 语法可编译" % len(py_files), "; ".join(bad[:5]))

    # 2) 本地模块导入可解析
    mods = local_modules()
    missing = []
    import_count = 0
    for p in py_files:
        try:
            tree = ast.parse(read(p))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    top = a.name.split(".")[0]
                    if top not in mods:
                        continue
                    import_count += 1
                    if a.name not in mods:      # import a.b.c 但 a.b.c 不是模块
                        missing.append("%s -> import %s" % (rel(p), a.name))
            elif isinstance(node, ast.ImportFrom):
                if node.level:                  # 相对导入，同包内必然存在
                    continue
                base = node.module or ""
                if base not in mods:
                    continue
                import_count += 1
                base_path = mods[base]
                defined = top_level_names(base_path)
                for a in node.names:
                    if a.name == "*":
                        continue
                    if ("%s.%s" % (base, a.name)) in mods:   # 是子模块
                        continue
                    if a.name in defined:                    # 是模块内定义的名字
                        continue
                    missing.append("%s -> from %s import %s" % (rel(p), base, a.name))
    check(not missing, "本地模块导入全部可解析（%d 处）" % import_count, "; ".join(missing[:5]))

    # 3) 资源文件存在
    res_missing = []
    res_found = 0
    for p in py_files:
        text = read(p)
        for rx in RESOURCE_PATTERNS:
            for m in rx.finditer(text):
                name = m.group(1)
                if not re.search(r"\.(ico|png|jpg|ttf)$", name, re.I):
                    continue
                res_found += 1
                target = os.path.join(SRC, "assets", name)
                if not os.path.isfile(target):
                    res_missing.append("%s 引用 assets/%s 不存在" % (rel(p), name))
    check(not res_missing, "assets 资源引用可达（%d 处）" % res_found, "; ".join(sorted(set(res_missing))[:5]))

    # 4) 导入模板路径由 config 指向，目录必须存在
    cfg = read(os.path.join(SRC, "config.py"))
    check('TEMPLATE_DIR' in cfg and '导入模板' in cfg, "config 声明了 TEMPLATE_DIR")
    check(os.path.isdir(os.path.join(SRC, "导入模板")), "TEMPLATE_DIR 指向的目录存在")


# ---------------------------------------------------------------- S3 归档一致

def snapshot_diff(live: str, snap: str) -> list[str]:
    """比较两个目录的逐字节一致性，返回差异描述。"""
    problems = []
    if not os.path.isdir(snap):
        return ["归档目录不存在：%s" % rel(snap)]
    live_files = {rel(p, live): p for p in walk_files(live, {"__pycache__"})}
    snap_files = {rel(p, snap): p for p in walk_files(snap, {"__pycache__"})}

    for k in sorted(set(live_files) - set(snap_files)):
        problems.append("归档缺少 %s" % k)
    for k in sorted(set(snap_files) - set(live_files)):
        problems.append("归档多出 %s" % k)
    for k in sorted(set(live_files) & set(snap_files)):
        if sha256(live_files[k]) != sha256(snap_files[k]):
            problems.append("内容不同 %s" % k)
    return problems


def s3_archive_consistency() -> None:
    print("\n[S3] 归档一致")
    ver = app_version()
    rel_dir = os.path.join(RELEASES, "v" + ver)
    if not check(os.path.isdir(rel_dir), "归档目录 releases/v%s 存在" % ver, "请先 --archive"):
        return

    for sub, live in (("source", SRC), ("docs", DOCS)):
        snap = os.path.join(rel_dir, sub)
        problems = snapshot_diff(live, snap)
        live_name = "src" if sub == "source" else "docs"
        n_snap = len(walk_files(snap, {"__pycache__"})) if os.path.isdir(snap) else 0
        check(not problems,
              "releases/v%s/%s 与 %s/ 逐字节一致（%d 个文件）" % (ver, sub, live_name, n_snap),
              "; ".join(problems[:6]))

    sums = os.path.join(rel_dir, "SHA256SUMS.txt")
    if not check(os.path.isfile(sums), "SHA256SUMS.txt 存在"):
        return
    bad = []
    total = 0
    for line in read(sums).splitlines():
        line = line.strip()
        if not line:
            continue
        m = re.match(r"^([0-9a-f]{64})\s+\*?(.+)$", line)
        if not m:
            bad.append("格式异常：%s" % line[:60])
            continue
        digest, name = m.group(1), m.group(2)
        total += 1
        p = os.path.join(rel_dir, name.replace("/", os.sep))
        if not os.path.isfile(p):
            bad.append("文件缺失：%s" % name)
        elif sha256(p) != digest:
            bad.append("哈希不符：%s" % name)
    check(not bad, "SHA256SUMS 全部可校验（%d 条）" % total, "; ".join(bad[:5]))

    for f in ("CHANGELOG.md", "功能说明.md"):
        check(os.path.isfile(os.path.join(rel_dir, f)), "releases/v%s/%s 存在" % (ver, f))


# ---------------------------------------------------------------- S4 敏感排除

SECRET_PATTERNS = [
    (re.compile(r"[A-Za-z]:\\\\[A-Za-z]|[A-Za-z]:/[A-Za-z]"), "硬编码盘符路径"),
    (re.compile(r"/workspace/|/home/[a-z]+/|/Users/[A-Za-z]+/"), "硬编码 POSIX 路径"),
    (re.compile(r"\b(?!127\.|0\.0\.0\.0|192\.168\.|10\.|255\.)\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b"), "疑似真实 IP"),
    (re.compile(r"(?i)(password|passwd|secret|token)\s*[:=]\s*[\"'][^\"']{8,}[\"']"), "疑似硬编码凭据"),
]

FORBIDDEN_IN_REPO = [
    (re.compile(r"\.exe$", re.I), "可执行文件"),
    (re.compile(r"\.db$|\.db-wal$|\.db-shm$", re.I), "数据库文件"),
    (re.compile(r"vault\.json$", re.I), "密钥文件"),
]

GITIGNORE_MUST_HAVE = ["*.exe", "data/", "vault.json", "__pycache__/", "*.db"]


def s4_sensitive() -> None:
    print("\n[S4] 敏感排除")

    gi = read(os.path.join(ROOT, ".gitignore"))
    for pat in GITIGNORE_MUST_HAVE:
        check(pat in gi, ".gitignore 包含 %r" % pat)

    # 仓库内容里不应出现构建产物 / 数据库 / 密钥
    offenders = []
    for p in walk_files(ROOT, {"__pycache__", ".git", "dist", "releases"}):
        for rx, label in FORBIDDEN_IN_REPO:
            if rx.search(p):
                offenders.append("%s（%s）" % (rel(p), label))
    check(not offenders, "src/docs/tests 内无构建产物与数据文件", "; ".join(offenders[:5]))

    # dist/ 只允许 README.md 与（本地保留的）exe
    dist_dir = os.path.join(ROOT, "dist")
    dist_bad = [f for f in os.listdir(dist_dir)
                if f not in ("README.md",) and not f.lower().endswith(".exe")]
    check(not dist_bad, "dist/ 只有 README.md 与本地 exe", str(dist_bad))

    # 源码里不应有硬编码路径 / 真实 IP / 明文凭据
    hits: dict[str, list[str]] = {}
    scanned = 0
    for p in walk_files(SRC, {"__pycache__"}):
        if not p.endswith((".py", ".bat", ".txt", ".md")):
            continue
        scanned += 1
        text = read(p)
        for i, line in enumerate(text.splitlines(), 1):
            s = line.strip()
            if s.startswith("#"):
                continue
            for rx, label in SECRET_PATTERNS:
                if rx.search(line):
                    hits.setdefault(label, []).append("%s:%d %s" % (rel(p), i, s[:70]))
    check(not hits, "源码无硬编码路径 / IP / 凭据（扫描 %d 个文件）" % scanned,
          "; ".join("%s ×%d" % (k, len(v)) for k, v in hits.items()))
    if VERBOSE:
        for k, v in hits.items():
            for line in v[:5]:
                print("        [%s] %s" % (k, line))

    # 默认密码是设计的一部分（首次登录用），不算泄露，但要确认文档有提醒
    cfg = read(os.path.join(SRC, "config.py"))
    if re.search(r'DEFAULT_PASSWORD\s*=\s*["\']', cfg):
        readme = read(os.path.join(ROOT, "README.md"))
        if "123456" in readme and ("修改" in readme or "务必" in readme):
            ok("默认密码已在 README 中提示修改")
        else:
            warn("config.DEFAULT_PASSWORD 存在，但 README 未提示首次登录后修改")

    # 备份/数据目录不应被误提交（只在本地存在）
    for d in ("data", "src/data", "导出报表"):
        p = os.path.join(ROOT, d.replace("/", os.sep))
        if os.path.isdir(p):
            warn("%s/ 存在（本地数据目录，确认未被提交）" % d)


# ---------------------------------------------------------------- S5 版本一致

def s5_version() -> None:
    print("\n[S5] 版本一致")
    ver = app_version()
    if not check(bool(ver), "config.APP_VERSION 可读出"):
        return
    if VERBOSE:
        print("        当前版本：%s" % ver)

    readme = read(os.path.join(ROOT, "README.md"))
    # README 用加粗写法 **当前版本**：5.2.1
    check(("- **当前版本**：%s" % ver) in readme or ("当前版本" in readme and ver in readme),
          "README.md 的版本号与 config 一致（%s）" % ver)

    cl = read(os.path.join(ROOT, "CHANGELOG.md"))
    check(("[%s]" % ver) in cl, "CHANGELOG.md 有 [%s] 条目" % ver)
    # 确认它是最新的一条
    first = re.search(r"^## \[([^\]]+)\]", cl, re.M)
    check(first is not None and first.group(1) == ver,
          "CHANGELOG.md 最新条目为 %s" % ver,
          first.group(1) if first else "未找到条目")

    ov = read(os.path.join(DOCS, "版本总览.md"))
    check(("**%s**" % ver) in ov or ("当前版本：**%s**" % ver) in ov,
          "docs/版本总览.md 标注当前版本 %s" % ver)
    check(os.path.isfile(os.path.join(DOCS, "历史版本", "V%s.md" % ver)),
          "docs/历史版本/V%s.md 存在" % ver)

    handoff = read(os.path.join(DOCS, "AI_HANDOFF.md"))
    check(ver in handoff, "docs/AI_HANDOFF.md 标注版本 %s" % ver)

    # 归档目录版本
    rel_dirs = sorted(d for d in os.listdir(RELEASES) if d.startswith("v"))
    check(("v" + ver) in rel_dirs, "releases/ 含 v%s" % ver, str(rel_dirs))


# ---------------------------------------------------------------- S6 文档归档

DOC_MIN_LINES = {
    "AI_HANDOFF.md": 150,
    "开发文档.md": 150,
    "打包与分发.md": 60,
    "使用说明.md": 100,
    "版本总览.md": 60,
    "程序重建规格说明书.md": 500,
}

HANDOFF_MUST_COVER = [
    ("入口", ["main.py", "入口"]),
    ("构建/运行", ["pip install", "main.py"]),
    ("测试", ["selfcheck"]),
    ("数据层", ["db.py", "SQLite"]),
    ("铁律", ["不可改", "PRAGMA key"]),
]


def s6_docs() -> None:
    print("\n[S6] 文档与归档完整")
    for name, min_lines in DOC_MIN_LINES.items():
        p = os.path.join(DOCS, name)
        if not os.path.isfile(p):
            fail("docs/%s 缺失" % name)
            continue
        n = len(read(p).splitlines())
        check(n >= min_lines, "docs/%s 内容充实（%d 行 ≥ %d）" % (name, n, min_lines))

    hist = [f for f in os.listdir(HIST) if f.lower().endswith(".md")] if os.path.isdir(HIST) else []
    check(len(hist) >= 29, "docs/历史版本 至少 29 份版本说明", "实际 %d 份" % len(hist))

    handoff = read(os.path.join(DOCS, "AI_HANDOFF.md"))
    for label, keys in HANDOFF_MUST_COVER:
        check(all(k in handoff for k in keys), "AI_HANDOFF 覆盖「%s」" % label)

    # 归档目录结构
    ver = app_version()
    rel_dir = os.path.join(RELEASES, "v" + ver)
    for sub in ("source", "docs"):
        check(os.path.isdir(os.path.join(rel_dir, sub)), "releases/v%s/%s/ 存在" % (ver, sub))
    check(os.path.isfile(os.path.join(DOCS, "历史版本", "V%s.md" % ver)),
          "本版版本说明已归档")

    # README 里引用的文档链接都要存在
    readme = read(os.path.join(ROOT, "README.md"))
    broken = []
    for m in re.finditer(r"\]\((docs/[^)#]+|CHANGELOG\.md)\)", readme):
        target = m.group(1)
        if not os.path.exists(os.path.join(ROOT, target.replace("/", os.sep))):
            broken.append(target)
    check(not broken, "README 内的文档链接均可打开", "; ".join(sorted(set(broken))))


# ---------------------------------------------------------------- 归档

def do_archive(version: str) -> int:
    ver = app_version()
    if version != ver:
        print("!! 版本不一致：参数 %s，config.APP_VERSION = %s" % (version, ver))
        return 1

    rel_dir = os.path.join(RELEASES, "v" + version)
    # 幂等判定：已归档的标志是 source/ 或 SHA256SUMS.txt 存在
    if os.path.isdir(os.path.join(rel_dir, "source")) or \
            os.path.isfile(os.path.join(rel_dir, "SHA256SUMS.txt")):
        print("!! releases/v%s 已归档，拒绝覆盖（幂等保护）" % version)
        return 1

    os.makedirs(rel_dir, exist_ok=True)
    for sub, live in (("source", SRC), ("docs", DOCS)):
        dst = os.path.join(rel_dir, sub)
        if os.path.isdir(dst):
            shutil.rmtree(dst)
        shutil.copytree(live, dst,
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    shutil.copy2(os.path.join(ROOT, "CHANGELOG.md"), os.path.join(rel_dir, "CHANGELOG.md"))

    if not os.path.isfile(os.path.join(rel_dir, "功能说明.md")):
        with io.open(os.path.join(rel_dir, "功能说明.md"), "w",
                     encoding="utf-8", newline="\n") as fp:
            fp.write("# 功能说明 · v%s\n\n（待补充）\n" % version)

    # SHA256SUMS：覆盖 source/ 与 docs/ 下所有文件 + CHANGELOG + 功能说明
    entries = []
    for sub in ("source", "docs"):
        base = os.path.join(rel_dir, sub)
        for p in walk_files(base, {"__pycache__"}):
            entries.append((rel(p, rel_dir), sha256(p)))
    for f in ("CHANGELOG.md", "功能说明.md"):
        p = os.path.join(rel_dir, f)
        if os.path.isfile(p):
            entries.append((f, sha256(p)))
    entries.sort()

    # newline='\n' 关键：Windows 默认写 \r\n，会让 sha256sum -c 在 Linux 上全部失败
    with io.open(os.path.join(rel_dir, "SHA256SUMS.txt"), "w",
                 encoding="utf-8", newline="\n") as fp:
        for name, digest in entries:
            fp.write("%s  %s\n" % (digest, name))

    total = sum(os.path.getsize(os.path.join(rel_dir, n.replace("/", os.sep))) for n, _ in entries)
    print("归档完成：releases/v%s" % version)
    print("  文件 %d 个，共 %.1f MB" % (len(entries), total / 1048576.0))
    print("  source/ %d 个  docs/ %d 个"
          % (len(walk_files(os.path.join(rel_dir, "source"), {"__pycache__"})),
             len(walk_files(os.path.join(rel_dir, "docs"), {"__pycache__"}))))
    return 0


# ---------------------------------------------------------------- 主流程

def main() -> int:
    if "--archive" in sys.argv:
        idx = sys.argv.index("--archive")
        if idx + 1 >= len(sys.argv):
            print("用法：python tests/selfcheck.py --archive <版本号>")
            return 2
        return do_archive(sys.argv[idx + 1])

    print("=" * 68)
    print(" 体测成绩管理系统 · 六场景静态自检")
    print(" 目录：%s" % ROOT)
    print(" 版本：%s" % (app_version() or "未知"))
    print("=" * 68)

    s1_structure()
    s2_references()
    s3_archive_consistency()
    s4_sensitive()
    s5_version()
    s6_docs()

    if VERBOSE:
        print("\n明细：")
        for line in DETAILS:
            print(line)

    print("\n" + "-" * 68)
    print(" PASS %d    FAIL %d    WARN %d" % (PASSED, FAILED, WARNED))
    if FAILED:
        print("\n 失败项：")
        for line in DETAILS:
            if "FAIL" in line:
                print(line)
    print(" RESULT: %s" % ("ALL PASS" if FAILED == 0 else "HAS FAILURES"))
    print("-" * 68)
    return 0 if FAILED == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
