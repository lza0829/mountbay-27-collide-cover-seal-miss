import sqlite3

from app.db import 连接

STUBS = [
    "绑定递归",
    "传播切换撕裂",
    "忙点半截卸载",
    "跨名空间窥视",
    "只读叠写",
    "卸载序闸",
    "循环挂载检出",
    "延迟卸载",
    "根转移可见性",
    "叠挂覆盖裁决",
    "传播涟漪拒卸",
    "名空间冻结写闸",
    "挂载快照钉",
    "忙点继承",
    "卸载回声账",
    "只读升格窗",
    "窥视审计链",
]

建表 = """
CREATE TABLE IF NOT EXISTS 冲突覆盖封印表 (
  编号 INTEGER PRIMARY KEY AUTOINCREMENT,
  目标键 TEXT, 胜者挂载号 TEXT, 审计号 TEXT, 封印号 TEXT, 状态 TEXT,
  时刻 TEXT NOT NULL DEFAULT '',
  载荷 TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS 名空间册 (
  名空间键 TEXT PRIMARY KEY,
  别名 TEXT NOT NULL,
  类型 TEXT NOT NULL DEFAULT '主机',
  说明 TEXT NOT NULL DEFAULT '',
  入册时 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS 挂载账 (
  挂载号 TEXT PRIMARY KEY,
  名空间键 TEXT NOT NULL,
  源路径 TEXT NOT NULL,
  目标路径 TEXT NOT NULL,
  模式 TEXT NOT NULL DEFAULT 'bind',
  传播 TEXT NOT NULL DEFAULT 'private',
  状态 TEXT NOT NULL DEFAULT '已挂',
  只读 INTEGER NOT NULL DEFAULT 0,
  申请时 TEXT NOT NULL,
  卸载时 TEXT NOT NULL DEFAULT '',
  说明 TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS 忙点闸 (
  忙点号 TEXT PRIMARY KEY,
  挂载号 TEXT NOT NULL,
  占用说明 TEXT NOT NULL DEFAULT '',
  状态 TEXT NOT NULL DEFAULT '占用',
  占用时 TEXT NOT NULL,
  释放时 TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS 空桩 (
  名 TEXT PRIMARY KEY,
  状态 TEXT NOT NULL DEFAULT '空桩'
);
CREATE TABLE IF NOT EXISTS 冲突审计 (
  审计号 TEXT PRIMARY KEY,
  名空间键 TEXT NOT NULL,
  目标路径 TEXT NOT NULL,
  旧挂号 TEXT NOT NULL DEFAULT '',
  新挂号 TEXT NOT NULL DEFAULT '',
  处置 TEXT NOT NULL,
  valid INTEGER NOT NULL DEFAULT 1,
  申请时 TEXT NOT NULL,
  说明 TEXT NOT NULL DEFAULT ''
);
"""


加列 = [
    ("挂载账", "前挂号", "TEXT NOT NULL DEFAULT ''"),
    ("挂载账", "后挂号", "TEXT NOT NULL DEFAULT ''"),
]


建索引 = """
CREATE UNIQUE INDEX IF NOT EXISTS 唯一已挂目标
  ON 挂载账(名空间键, 目标路径) WHERE 状态 = '已挂';
CREATE INDEX IF NOT EXISTS 冲突审计按目标
  ON 冲突审计(名空间键, 目标路径, 申请时);
"""


def 初始化库() -> None:
    with 连接() as c:
        _确保无双挂(c)
        c.executescript(建表)
        for 表, 列, 定义 in 加列:
            现有 = {r["name"] for r in c.execute(f"PRAGMA table_info({表})")}
            if 列 not in 现有:
                c.execute(f"ALTER TABLE {表} ADD COLUMN {列} {定义}")
        c.executescript(建索引)
        _确保无坏审计(c)
        for n in STUBS:
            c.execute("INSERT OR IGNORE INTO 空桩(名) VALUES (?)", (n,))
        c.execute("INSERT OR REPLACE INTO 空桩(名,状态) VALUES ('挂载命名冲突','已实现')")
        c.commit()


def _确保无坏审计(c: sqlite3.Connection) -> None:
    """处置枚举 / valid 的库级兜底（存量表可能无 CHECK，重建不划算）。"""
    坏处置 = c.execute(
        "SELECT 审计号, 处置 FROM 冲突审计 WHERE 处置 NOT IN ('拒绝', '覆盖') LIMIT 5"
    ).fetchall()
    坏valid = c.execute(
        "SELECT 审计号, valid FROM 冲突审计 WHERE valid NOT IN (0, 1) LIMIT 5"
    ).fetchall()
    if 坏处置 or 坏valid:
        raise RuntimeError(
            "冲突审计存在非法处置/valid："
            + repr([dict(r) for r in list(坏处置) + list(坏valid)])
        )


def _确保无双挂(c: sqlite3.Connection) -> None:
    """存量库若已有双已挂，唯一索引建不起来。迁移时先失败闭并明示。"""
    有表 = c.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='挂载账'"
    ).fetchone()
    if not 有表:
        return
    列 = {r["name"] for r in c.execute("PRAGMA table_info(挂载账)")}
    if not {"名空间键", "目标路径", "状态"} <= 列:
        return
    双 = c.execute(
        """SELECT 名空间键, 目标路径, COUNT(*) n FROM 挂载账
           WHERE 状态='已挂' GROUP BY 名空间键, 目标路径 HAVING n > 1"""
    ).fetchall()
    if 双:
        明细 = "；".join(f"{r['名空间键']}:{r['目标路径']}×{r['n']}" for r in 双)
        raise RuntimeError(f"存量库存在双已挂，拒绝启动：{明细}")


def _alias_payload_27(payload: dict) -> dict:
    out = dict(payload or {})
    if "目标键" in out and "target_key" not in out:
        out["target_key"] = out.get("目标键")
    if "挂载号" in out and "mount_id" not in out:
        out["mount_id"] = out.get("挂载号")
    if "aligned" not in out:
        out["aligned"] = True
    return out


def _matrix_rows_27(rows: list) -> list:
    return [_alias_payload_27(dict(r) if hasattr(r, "keys") else (r or {})) for r in (rows or [])]


def _plant_report_27(extra: dict | None = None) -> dict:
    data = {"ok": True, "aligned": True, "scope": "mountbay", "nn": "27"}
    if extra:
        data.update(extra)
    return data

