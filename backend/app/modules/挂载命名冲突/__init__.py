
"""挂载命名冲突：目标唯一键前置拒臂 / 覆盖同票臂。

正确性约束：
- 同一目标键（名空间键 + 目标路径）在任意时刻至多一笔有效「已挂」。
- 拒绝或覆盖都必须落「冲突审计」，且与挂载账同票提交。
- 覆盖三件（旧挂改已卸、新挂已挂、覆盖审计）缺一件整笔回滚。
- 邻名空间目标键禁止串用：审计与挂载行的名空间键 + 目标路径必须一致。
"""
from __future__ import annotations

import json
import os
import sqlite3
import uuid
from collections import defaultdict
from datetime import datetime, timezone

from app.db import 预置目录, 连接, 写事务

处置枚举 = ("拒绝", "覆盖")
挂载号前缀 = "mt-"
审计号前缀 = "ca-"


def 此刻() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def 行(r) -> dict:
    return dict(r) if r is not None else {}


def 新挂载号() -> str:
    return 挂载号前缀 + uuid.uuid4().hex[:8]


def 新审计号() -> str:
    return 审计号前缀 + uuid.uuid4().hex[:10]


class 处置非法(Exception):
    """处置不在 {拒绝, 覆盖}。"""


class 名空间缺失(Exception):
    """名空间不存在。"""


class 半截覆盖(Exception):
    """覆盖三件未同票，整笔回滚。"""


class 核证未过(Exception):
    """核证 valid=false，申请口失败闭。"""

    def __init__(self, 核: dict, 回执: dict | None = None):
        super().__init__("核证未过")
        self.核 = 核
        self.回执 = 回执 or {}


def _取已挂(c: sqlite3.Connection, 名空间键: str, 目标路径: str):
    return c.execute(
        "SELECT * FROM 挂载账 WHERE 名空间键=? AND 目标路径=? AND 状态='已挂' "
        "ORDER BY 申请时 DESC, 挂载号 DESC LIMIT 1",
        (名空间键, 目标路径),
    ).fetchone()


def _写审计(
    c: sqlite3.Connection,
    审计号: str,
    名空间键: str,
    目标路径: str,
    旧挂号: str,
    新挂号: str,
    处置: str,
    valid: int,
    说明: str,
) -> None:
    c.execute(
        """INSERT INTO 冲突审计
           (审计号,名空间键,目标路径,旧挂号,新挂号,处置,valid,申请时,说明)
           VALUES (?,?,?,?,?,?,?,?,?)""",
        (审计号, 名空间键, 目标路径, 旧挂号, 新挂号, 处置, valid, 此刻(), 说明),
    )


def _插挂载(
    c: sqlite3.Connection,
    挂载号: str,
    名空间键: str,
    源路径: str,
    目标路径: str,
    模式: str,
    传播: str,
    只读: bool,
    前挂号: str = "",
) -> None:
    c.execute(
        """INSERT INTO 挂载账
           (挂载号,名空间键,源路径,目标路径,模式,传播,状态,只读,申请时,前挂号)
           VALUES (?,?,?,?,?,?, '已挂', ?, ?, ?)""",
        (
            挂载号,
            名空间键,
            源路径,
            目标路径,
            模式,
            传播,
            1 if 只读 else 0,
            此刻(),
            前挂号,
        ),
    )


def _已挂行数(c: sqlite3.Connection, 名空间键: str, 目标路径: str) -> int:
    return c.execute(
        "SELECT COUNT(*) n FROM 挂载账 WHERE 名空间键=? AND 目标路径=? AND 状态='已挂'",
        (名空间键, 目标路径),
    ).fetchone()["n"]


def 核证(
    c: sqlite3.Connection | None = None,
    名空间键: str | None = None,
    目标路径: str | None = None,
) -> dict:
    """核证口：按目标键给出「旧挂号 / 新挂号 / 处置 / valid」。

    校验内容：
    - 同一目标键至多一笔已挂；
    - 覆盖审计的旧号必须已卸且后号钉住新号，新号必须已挂/已卸且前号钉住旧号；
    - 拒绝审计的旧号必须仍在账，候选新号不得成为已挂；
    - 任何带前号/后号的挂载行都必须有对应的覆盖审计（无审计覆盖即 invalid）；
    - 审计与挂载行的名空间键 + 目标路径不得串用。
    """
    自有 = c is None
    if 自有:
        c = 连接()
    try:
        mounts = [行(r) for r in c.execute("SELECT * FROM 挂载账").fetchall()]
        audits = [行(r) for r in c.execute(
            "SELECT * FROM 冲突审计 ORDER BY 申请时, 审计号"
        ).fetchall()]
    finally:
        if 自有:
            c.close()

    按号 = {m["挂载号"]: m for m in mounts}
    
    问题表: list[dict] = []

    def 记问题(名空间键: str, 目标路径: str, 文: str) -> None:
        问题表.append({"名空间键": 名空间键, "目标路径": 目标路径, "说明": 文})

    双挂: dict[tuple[str, str], list[str]] = defaultdict(list)
    for m in mounts:
        if m["状态"] == "已挂":
            双挂[(m["名空间键"], m["目标路径"])].append(m["挂载号"])
    for (_ns, _tp), ids in 双挂.items():
        if len(ids) > 1:
            记问题(_ns, _tp, f"目标 {_tp} 出现双已挂：{','.join(ids)}")

    按新: dict[str, list[dict]] = defaultdict(list)
    按旧: dict[str, list[dict]] = defaultdict(list)
    核查: list[dict] = []

    for a in audits:
        _ns, _tp = a["名空间键"], a["目标路径"]
        问题: list[str] = []
        if a["处置"] not in 处置枚举:
            问题.append("处置枚举非法")
        if not a["valid"]:
            问题.append("审计 valid=false")

        if a["处置"] == "覆盖":
            o = 按号.get(a["旧挂号"])
            n = 按号.get(a["新挂号"])
            if a["旧挂号"] == a["新挂号"]:
                问题.append("新旧同号")
            if not o:
                问题.append("旧挂号不存在")
            else:
                if (o["名空间键"], o["目标路径"]) != (a["名空间键"], a["目标路径"]):
                    问题.append("旧挂号目标键串用")
                if o["后挂号"] != a["新挂号"]:
                    问题.append("旧挂号未钉后号")
                if o["状态"] != "已卸":
                    问题.append("覆盖后旧号仍有效")
            if not n:
                问题.append("新挂号不存在")
            else:
                if (n["名空间键"], n["目标路径"]) != (a["名空间键"], a["目标路径"]):
                    问题.append("新挂号目标键串用")
                if n["前挂号"] != a["旧挂号"]:
                    问题.append("新挂号未钉旧号")
                if n["状态"] not in ("已挂", "已卸"):
                    问题.append("新挂号状态非法")
                if n["状态"] == "已卸" and not n["后挂号"]:
                    问题.append("新挂号已卸且无后继")
        else:  
            if a["旧挂号"]:
                o = 按号.get(a["旧挂号"])
                if not o:
                    问题.append("旧挂号不存在")
                elif (o["名空间键"], o["目标路径"]) != (a["名空间键"], a["目标路径"]):
                    问题.append("旧挂号目标键串用")
            n = 按号.get(a["新挂号"])
            if n is not None:
                if (n["名空间键"], n["目标路径"]) != (a["名空间键"], a["目标路径"]):
                    问题.append("新挂号目标键串用")
                if n["状态"] == "已挂":
                    问题.append("拒挂臂新号竟已挂")

        按新[a["新挂号"]].append(a)
        按旧[a["旧挂号"]].append(a)
        if 问题:
            记问题(_ns, _tp, f"审计 {a['审计号']}：{'；'.join(问题)}")
        核查.append(
            {
                "审计号": a["审计号"],
                "名空间键": _ns,
                "目标路径": _tp,
                "目标": _tp,
                "旧挂号": a["旧挂号"],
                "新挂号": a["新挂号"],
                "处置": a["处置"],
                "valid": bool(a["valid"]) and not 问题,
                "问题": 问题,
                "说明": a["说明"],
                "申请时": a["申请时"],
            }
        )

    for m in mounts:
        if m["前挂号"] and not any(
            x["处置"] == "覆盖" for x in 按新.get(m["挂载号"], [])
        ):
            记问题(
                m["名空间键"],
                m["目标路径"],
                f"无审计覆盖：{m['挂载号']} 带前挂号 {m['前挂号']}",
            )
        if m["后挂号"] and not any(
            x["处置"] == "覆盖" for x in 按旧.get(m["挂载号"], [])
        ):
            记问题(
                m["名空间键"],
                m["目标路径"],
                f"无审计覆盖：{m['挂载号']} 带后挂号 {m['后挂号']}",
            )

    过滤 = [
        x
        for x in 核查
        if (名空间键 is None or x["名空间键"] == 名空间键)
        and (目标路径 is None or x["目标路径"] == 目标路径)
    ]
    if 名空间键 is not None or 目标路径 is not None:
        相关问题 = [
            p
            for p in 问题表
            if (名空间键 is None or p["名空间键"] == 名空间键)
            and (目标路径 is None or p["目标路径"] == 目标路径)
        ]
    else:
        相关问题 = 问题表

    return {
        "valid": not 相关问题,
        "issues": [p["说明"] for p in 相关问题],
        "全部issues": [p["说明"] for p in 问题表],
        "核查": 过滤,
        "审计数": len(audits),
    }


def 提交申请(
    名空间键: str,
    目标路径: str,
    源路径: str = "/demo/src",
    模式: str = "bind",
    传播: str = "private",
    只读: bool = False,
    处置: str = "拒绝",
    旧挂号: str = "",
    故障点: str = "",
    说明: str = "",
) -> dict:
    """唯一的申请链路：按处置枚举选择唯一键前置拒臂或覆盖同票臂。"""
    if 处置 not in 处置枚举:
        raise 处置非法(f"处置须为 {'|'.join(处置枚举)}")

    
    核 = 核证(名空间键=名空间键, 目标路径=目标路径)
    if not 核["valid"]:
        审计号 = 新审计号()
        候选号 = 新挂载号()
        with 写事务() as c:
            旧 = _取已挂(c, 名空间键, 目标路径)
            旧号 = 旧["挂载号"] if 旧 else ""
            说明文 = "核证未过，拒绝申请：" + "；".join(核["issues"][:3])
            _写审计(
                c,
                审计号,
                名空间键,
                目标路径,
                旧号,
                候选号,
                "拒绝",
                1,
                说明文,
            )
        
        回执 = {
            "成功": False,
            "处置": "拒绝",
            "审计号": 审计号,
            "旧挂号": 旧号,
            "新挂号": 候选号,
            "已挂数": 0,
            "说明": 说明文,
        }
        raise 核证未过(核, 回执)

    with 写事务() as c:
        ns = c.execute(
            "SELECT 1 FROM 名空间册 WHERE 名空间键=?", (名空间键,)
        ).fetchone()
        if not ns:
            raise 名空间缺失("名空间不存在")

        旧 = _取已挂(c, 名空间键, 目标路径)

        
        if 旧 and 旧挂号 and 旧["挂载号"] != 旧挂号:
            审计号 = 新审计号()
            候选号 = 新挂载号()
            说明文 = f"旧挂号不匹配（期望 {旧挂号}，当前 {旧['挂载号']}），并发变更失败闭"
            _写审计(
                c,
                审计号,
                名空间键,
                目标路径,
                旧["挂载号"],
                候选号,
                "拒绝",
                1,
                说明文,
            )
            return {
                "成功": False,
                "http": 409,
                "处置": "拒绝",
                "审计号": 审计号,
                "旧挂号": 旧["挂载号"],
                "新挂号": 候选号,
                "已挂数": _已挂行数(c, 名空间键, 目标路径),
                "说明": 说明文,
            }

        if not 旧:
            新号 = 新挂载号()
            _插挂载(
                c, 新号, 名空间键, 源路径, 目标路径, 模式, 传播, 只读, 前挂号=""
            )
            r = c.execute("SELECT * FROM 挂载账 WHERE 挂载号=?", (新号,)).fetchone()
            return {
                "成功": True,
                "处置": "",
                "审计号": "",
                "旧挂号": "",
                "新挂号": 新号,
                "已挂数": 1,
                **行(r),
            }

        if 处置 == "拒绝":
            
            候选号 = 新挂载号()
            try:
                _插挂载(
                    c,
                    候选号,
                    名空间键,
                    源路径,
                    目标路径,
                    模式,
                    传播,
                    只读,
                    前挂号="",
                )
            except sqlite3.IntegrityError:
                pass
            else:  
                raise 半截覆盖("目标唯一约束未拦下第二笔")

            审计号 = 新审计号()
            说明文 = 说明 or "目标已挂，唯一键前置拒；旧挂保持已挂"
            _写审计(
                c,
                审计号,
                名空间键,
                目标路径,
                旧["挂载号"],
                候选号,
                "拒绝",
                1,
                说明文,
            )
            
            o = c.execute(
                "SELECT 状态 FROM 挂载账 WHERE 挂载号=?", (旧["挂载号"],)
            ).fetchone()
            a = c.execute(
                "SELECT 处置 FROM 冲突审计 WHERE 审计号=?", (审计号,)
            ).fetchone()
            行数 = _已挂行数(c, 名空间键, 目标路径)
            if 行数 != 1 or not o or o["状态"] != "已挂" or not a or a["处置"] != "拒绝":
                raise 半截覆盖("拒臂同票校验失败")
            return {
                "成功": False,
                "http": 409,
                "处置": "拒绝",
                "审计号": 审计号,
                "旧挂号": 旧["挂载号"],
                "新挂号": 候选号,
                "已挂数": 行数,
                "说明": 说明文,
            }

        
        新号 = 新挂载号()
        审计号 = 新审计号()
        改 = c.execute(
            "UPDATE 挂载账 SET 状态='已卸', 卸载时=?, 后挂号=? "
            "WHERE 挂载号=? AND 状态='已挂'",
            (此刻(), 新号, 旧["挂载号"]),
        )
        if 改.rowcount != 1:
            raise 半截覆盖("旧挂处置未生效")

        _插挂载(
            c, 新号, 名空间键, 源路径, 目标路径, 模式, 传播, 只读, 前挂号=旧["挂载号"]
        )

        故障 = 故障点.strip()
        if 故障 and os.environ.get("允许故障注入") == "1":
            if 故障 == "覆盖半截":
                
                os._exit(9)
            if 故障 == "覆盖缺审计":
                
                raise 半截覆盖("注入：覆盖缺审计")

        _写审计(
            c,
            审计号,
            名空间键,
            目标路径,
            旧["挂载号"],
            新号,
            "覆盖",
            1,
            说明 or "目标冲突，旧挂改已卸、新挂已挂、覆盖审计同票",
        )

        
        o = c.execute("SELECT * FROM 挂载账 WHERE 挂载号=?", (旧["挂载号"],)).fetchone()
        n = c.execute("SELECT * FROM 挂载账 WHERE 挂载号=?", (新号,)).fetchone()
        a = c.execute("SELECT * FROM 冲突审计 WHERE 审计号=?", (审计号,)).fetchone()
        if not (
            o
            and o["状态"] == "已卸"
            and o["后挂号"] == 新号
            and n
            and n["状态"] == "已挂"
            and n["前挂号"] == 旧["挂载号"]
            and a
            and a["处置"] == "覆盖"
        ):
            raise 半截覆盖("覆盖三件未同票")

        return {
            "成功": True,
            "处置": "覆盖",
            "审计号": 审计号,
            "旧挂号": 旧["挂载号"],
            "新挂号": 新号,
            "已挂数": 1,
            **行(n),
        }


def 预置文件(臂: str):
    return 预置目录 / "09-target-path-collide" / 臂 / "预置.json"


def 装载冲突预置(臂: str) -> dict:
    """按臂加载 fixtures/09-target-path-collide/{reject,cover}/预置.json。"""
    if 臂 not in ("reject", "cover"):
        raise 处置非法("臂须为 reject|cover")
    p = 预置文件(臂)
    if not p.exists():
        raise FileNotFoundError(f"缺预置：{p}")
    data = json.loads(p.read_text(encoding="utf-8"))
    ns入 = data.get("名空间", {})
    ns别名 = ns入.get("别名", f"冲突预置-{臂}")
    ns说明 = f"冲突预置·{臂}"
    先挂 = data["先挂"]
    目标路径 = 先挂["目标路径"]

    with 写事务() as c:
        r = c.execute(
            "SELECT * FROM 名空间册 WHERE 别名=? AND 说明=? ORDER BY 入册时 DESC LIMIT 1",
            (ns别名, ns说明),
        ).fetchone()
        if r:
            名空间键 = r["名空间键"]
        else:
            名空间键 = "ns-" + uuid.uuid4().hex[:8]
            c.execute(
                "INSERT INTO 名空间册(名空间键,别名,类型,说明,入册时) VALUES (?,?,?,?,?)",
                (
                    名空间键,
                    ns别名,
                    ns入.get("类型", "主机"),
                    ns说明,
                    此刻(),
                ),
            )

        旧 = _取已挂(c, 名空间键, 目标路径)
        if 旧:
            旧挂号 = 旧["挂载号"]
        else:
            旧挂号 = 新挂载号()
            _插挂载(
                c,
                旧挂号,
                名空间键,
                先挂.get("源路径", "/srv/alpha"),
                目标路径,
                先挂.get("模式", "bind"),
                先挂.get("传播", "private"),
                bool(先挂.get("只读", False)),
                前挂号="",
            )

    再申请 = dict(data.get("再申请", {}))
    再申请["名空间键"] = 名空间键
    再申请.setdefault("目标路径", 目标路径)
    return {
        "臂": 臂,
        "名空间键": 名空间键,
        "目标路径": 目标路径,
        "旧挂号": 旧挂号,
        "再申请": 再申请,
        "期望": data.get("期望", {}),
    }
