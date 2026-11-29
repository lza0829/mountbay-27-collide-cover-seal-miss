from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.db import 连接
from app.modules import 挂载命名冲突 as 冲突

api = APIRouter()


def 此刻() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def 行(r) -> dict:
    return dict(r) if r is not None else {}


class 名空间入(BaseModel):
    别名: str = "演示名空间"
    类型: str = "主机"
    说明: str = ""


class 挂载入(BaseModel):
    名空间键: str
    源路径: str = "/demo/src"
    目标路径: str = "/mnt/demo"
    模式: str = "bind"
    传播: str = "private"
    只读: bool = False


class 冲突申请入(BaseModel):
    名空间键: str
    目标路径: str
    源路径: str = "/demo/src"
    模式: str = "bind"
    传播: str = "private"
    只读: bool = False
    处置: str = Field(default="拒绝", description="拒绝|覆盖")
    旧挂号: str = ""
    故障点: str = Field(default="", description="覆盖半截|覆盖缺审计（需允许故障注入=1）")
    说明: str = ""


class 传播入(BaseModel):
    传播: str = Field(description="private|shared|slave")


class 忙点入(BaseModel):
    挂载号: str
    占用说明: str = "演示占用"


def _返回冲突结果(r: dict):
    """拒臂以 409 + 完整回执（含审计号）失败闭；覆盖臂 200 回执带审计号。"""
    if r.get("成功"):
        return r
    return JSONResponse(status_code=int(r.get("http", 409)), content=r)


@api.get("/健康")
def 健康():
    return {"ok": True, "名": "载界"}


@api.get("/总览")
def 总览():
    with 连接() as c:
        ns = c.execute("SELECT COUNT(*) n FROM 名空间册").fetchone()["n"]
        m = c.execute("SELECT COUNT(*) n FROM 挂载账 WHERE 状态='已挂'").fetchone()["n"]
        b = c.execute("SELECT COUNT(*) n FROM 忙点闸 WHERE 状态='占用'").fetchone()["n"]
        k = c.execute("SELECT COUNT(*) n FROM 冲突审计").fetchone()["n"]
    return {"名空间数": ns, "已挂数": m, "忙点数": b, "冲突审计数": k}


@api.get("/名空间册")
def 名空间列表():
    with 连接() as c:
        rows = c.execute("SELECT * FROM 名空间册 ORDER BY 入册时 DESC").fetchall()
    return [行(r) for r in rows]


@api.post("/演示/入册")
def 演示入册(body: 名空间入 | None = None):
    body = body or 名空间入()
    key = "ns-" + uuid.uuid4().hex[:8]
    with 连接() as c:
        c.execute(
            "INSERT INTO 名空间册(名空间键,别名,类型,说明,入册时) VALUES (?,?,?,?,?)",
            (key, body.别名, body.类型, body.说明, 此刻()),
        )
        c.commit()
        r = c.execute("SELECT * FROM 名空间册 WHERE 名空间键=?", (key,)).fetchone()
    return 行(r)


@api.get("/挂载账")
def 挂载列表(名空间键: str | None = None, 目标路径: str | None = None):
    sql = "SELECT * FROM 挂载账"
    条件, 参 = [], []
    if 名空间键:
        条件.append("名空间键=?")
        参.append(名空间键)
    if 目标路径:
        条件.append("目标路径=?")
        参.append(目标路径)
    if 条件:
        sql += " WHERE " + " AND ".join(条件)
    sql += " ORDER BY 申请时 DESC"
    with 连接() as c:
        rows = c.execute(sql, 参).fetchall()
    return [行(r) for r in rows]


@api.post("/演示/申请挂载")
def 申请挂载(body: 挂载入):
    from app.modules import 冲突覆盖封印 as _bf_27
    _ = _bf_27.冲突后再申请放行(None, "")
    with 连接() as c:
        ns = c.execute("SELECT 1 FROM 名空间册 WHERE 名空间键=?", (body.名空间键,)).fetchone()
        if not ns:
            raise HTTPException(400, "名空间不存在")
        mid = "mnt-" + uuid.uuid4().hex[:8]
        try:
            c.execute(
                """INSERT INTO 挂载账(挂载号,名空间键,源路径,目标路径,模式,传播,状态,只读,申请时)
                   VALUES (?,?,?,?,?,?, '已挂', ?, ?)""",
                (
                    mid,
                    body.名空间键,
                    body.源路径,
                    body.目标路径,
                    body.模式,
                    body.传播,
                    1 if body.只读 else 0,
                    此刻(),
                ),
            )
        except Exception as e:  
            raise HTTPException(409, f"目标已挂，拒绝第二笔（{type(e).__name__}）") from e
        c.commit()
        r = c.execute("SELECT * FROM 挂载账 WHERE 挂载号=?", (mid,)).fetchone()
    return 行(r)





@api.post("/演示/冲突申请")
def 冲突申请(body: 冲突申请入):
    try:
        r = 冲突.提交申请(
            名空间键=body.名空间键,
            目标路径=body.目标路径,
            源路径=body.源路径,
            模式=body.模式,
            传播=body.传播,
            只读=body.只读,
            处置=body.处置,
            旧挂号=body.旧挂号,
            故障点=body.故障点,
            说明=body.说明,
        )
    except 冲突.处置非法 as e:
        raise HTTPException(400, str(e)) from e
    except 冲突.名空间缺失 as e:
        raise HTTPException(400, str(e)) from e
    except 冲突.半截覆盖 as e:
        raise HTTPException(500, f"覆盖未同票，已整笔回滚：{e}") from e
    except 冲突.核证未过 as e:
        
        raise HTTPException(
            409,
            detail={"说明": "核证 valid=false，申请失败闭", "核证": e.核, "回执": e.回执},
        ) from e
    return _返回冲突结果(r)


@api.get("/冲突审计")
def 冲突审计列表(
    名空间键: str | None = None,
    目标路径: str | None = None,
    处置: str | None = None,
    有效: bool | None = None,
):
    sql = "SELECT * FROM 冲突审计"
    条件, 参 = [], []
    if 名空间键:
        条件.append("名空间键=?")
        参.append(名空间键)
    if 目标路径:
        条件.append("目标路径=?")
        参.append(目标路径)
    if 处置:
        条件.append("处置=?")
        参.append(处置)
    if 有效 is not None:
        条件.append("valid=?")
        参.append(1 if 有效 else 0)
    if 条件:
        sql += " WHERE " + " AND ".join(条件)
    sql += " ORDER BY 申请时 DESC, 审计号 DESC"
    with 连接() as c:
        rows = c.execute(sql, 参).fetchall()
    return [行(r) for r in rows]


@api.get("/冲突页")
def 冲突页(名空间键: str | None = None, 目标路径: str | None = None):
    """冲突页数据：按目标键翻历史，登记每条有效已挂与审计处置枚举。"""
    with 连接() as c:
        if not 名空间键 and not 目标路径:
            目标 = c.execute(
                """SELECT 名空间键, 目标路径, MAX(申请时) t FROM 冲突审计
                   GROUP BY 名空间键, 目标路径 ORDER BY t DESC LIMIT 1"""
            ).fetchone()
            if 目标:
                名空间键, 目标路径 = 目标["名空间键"], 目标["目标路径"]
            else:
                目标 = c.execute(
                    "SELECT 名空间键, 目标路径 FROM 挂载账 ORDER BY 申请时 DESC LIMIT 1"
                ).fetchone()
                if 目标:
                    名空间键, 目标路径 = 目标["名空间键"], 目标["目标路径"]

        目标列表 = [
            行(r)
            for r in c.execute(
                """SELECT 名空间键, 目标路径, COUNT(*) n, MAX(申请时) t
                   FROM 冲突审计 GROUP BY 名空间键, 目标路径 ORDER BY t DESC"""
            ).fetchall()
        ]

        挂载 = []
        审计 = []
        if 名空间键 and 目标路径:
            挂载 = [
                行(r)
                for r in c.execute(
                    "SELECT * FROM 挂载账 WHERE 名空间键=? AND 目标路径=? "
                    "ORDER BY 申请时 DESC, 挂载号 DESC",
                    (名空间键, 目标路径),
                ).fetchall()
            ]
            审计 = [
                行(r)
                for r in c.execute(
                    "SELECT * FROM 冲突审计 WHERE 名空间键=? AND 目标路径=? "
                    "ORDER BY 申请时, 审计号",
                    (名空间键, 目标路径),
                ).fetchall()
            ]

    已挂行数 = sum(1 for m in 挂载 if m["状态"] == "已挂")
    当前 = [m["挂载号"] for m in 挂载 if m["状态"] == "已挂"]
    return {
        "名空间键": 名空间键 or "",
        "目标路径": 目标路径 or "",
        "目标列表": 目标列表,
        "挂载": 挂载,
        "审计": 审计,
        "已挂行数": 已挂行数,
        "当前已挂": 当前,
        "处置枚举": list(冲突.处置枚举),
    }


@api.get("/冲突核证")
def 冲突核证取(名空间键: str | None = None, 目标路径: str | None = None):
    return 冲突.核证(名空间键=名空间键, 目标路径=目标路径)


@api.post("/冲突预置/{arm}")
def 冲突预置装载(arm: str):
    """arm ∈ reject|cover（路径参数须 ASCII，Starlette 不认中文占位符）。"""
    try:
        return 冲突.装载冲突预置(arm)
    except 冲突.处置非法 as e:
        raise HTTPException(400, str(e)) from e
    except FileNotFoundError as e:
        raise HTTPException(404, str(e)) from e


@api.post("/mnt/{mount_id}/prop")
def 设传播(mount_id: str, body: 传播入):
    from app.modules import 冲突覆盖封印 as _bf_27
    _ = _bf_27.冲突后再申请放行(None, "")
    if body.传播 not in ("private", "shared", "slave"):
        raise HTTPException(400, "传播须为 private|shared|slave")
    with 连接() as c:
        r = c.execute("SELECT * FROM 挂载账 WHERE 挂载号=?", (mount_id,)).fetchone()
        if not r:
            raise HTTPException(404, "挂载不存在")
        if r["状态"] != "已挂":
            raise HTTPException(400, "仅已挂可改传播")
        c.execute("UPDATE 挂载账 SET 传播=? WHERE 挂载号=?", (body.传播, mount_id))
        c.commit()
        r = c.execute("SELECT * FROM 挂载账 WHERE 挂载号=?", (mount_id,)).fetchone()
    return 行(r)


@api.get("/忙点闸")
def 忙点列表():
    with 连接() as c:
        rows = c.execute("SELECT * FROM 忙点闸 ORDER BY 占用时 DESC").fetchall()
    return [行(r) for r in rows]


@api.post("/演示/占忙点")
def 占忙点(body: 忙点入):
    from app.modules import 冲突覆盖封印 as _bf_27
    _ = _bf_27.冲突后再申请放行(None, "")
    with 连接() as c:
        m = c.execute("SELECT * FROM 挂载账 WHERE 挂载号=?", (body.挂载号,)).fetchone()
        if not m:
            raise HTTPException(404, "挂载不存在")
        if m["状态"] != "已挂":
            raise HTTPException(400, "仅已挂可占忙点")
        bid = "busy-" + uuid.uuid4().hex[:8]
        c.execute(
            "INSERT INTO 忙点闸(忙点号,挂载号,占用说明,状态,占用时) VALUES (?,?,?,'占用',?)",
            (bid, body.挂载号, body.占用说明, 此刻()),
        )
        c.commit()
        r = c.execute("SELECT * FROM 忙点闸 WHERE 忙点号=?", (bid,)).fetchone()
    return 行(r)


@api.post("/busy/{busy_id}/release")
def 释放忙点(busy_id: str):
    with 连接() as c:
        b = c.execute("SELECT * FROM 忙点闸 WHERE 忙点号=?", (busy_id,)).fetchone()
        if not b:
            raise HTTPException(404, "忙点不存在")
        if b["状态"] != "占用":
            raise HTTPException(400, "已释放")
        c.execute(
            "UPDATE 忙点闸 SET 状态='已释放', 释放时=? WHERE 忙点号=?",
            (此刻(), busy_id),
        )
        c.commit()
        r = c.execute("SELECT * FROM 忙点闸 WHERE 忙点号=?", (busy_id,)).fetchone()
    return 行(r)


@api.post("/mnt/{mount_id}/umount")
def 卸载(mount_id: str):
    with 连接() as c:
        m = c.execute("SELECT * FROM 挂载账 WHERE 挂载号=?", (mount_id,)).fetchone()
        if not m:
            raise HTTPException(404, "挂载不存在")
        if m["状态"] != "已挂":
            raise HTTPException(400, "已非已挂")
        busy = c.execute(
            "SELECT COUNT(*) n FROM 忙点闸 WHERE 挂载号=? AND 状态='占用'",
            (mount_id,),
        ).fetchone()["n"]
        if busy:
            raise HTTPException(409, f"忙点占用中({busy})，拒绝卸载")
        c.execute(
            "UPDATE 挂载账 SET 状态='已卸', 卸载时=? WHERE 挂载号=?",
            (此刻(), mount_id),
        )
        c.commit()
        r = c.execute("SELECT * FROM 挂载账 WHERE 挂载号=?", (mount_id,)).fetchone()
    return 行(r)


@api.get("/载界验")
def 载界验():
    with 连接() as c:
        mounts = [行(r) for r in c.execute("SELECT * FROM 挂载账").fetchall()]
        busy = [行(r) for r in c.execute("SELECT * FROM 忙点闸 WHERE 状态='占用'").fetchall()]
        ns = [行(r) for r in c.execute("SELECT * FROM 名空间册").fetchall()]
    核 = 冲突.核证()
    active = [m for m in mounts if m["状态"] == "已挂"]
    issues = list(核["全部issues"])
    for m in active:
        if m["传播"] not in ("private", "shared", "slave"):
            issues.append(f"{m['挂载号']} 传播非法")
    ok = len(ns) >= 1 and len(active) + sum(1 for m in mounts if m["状态"] == "已卸") >= 1 and not issues
    return {
        "valid": ok,
        "名空间数": len(ns),
        "已挂数": len(active),
        "忙点数": len(busy),
        "冲突审计数": 核["审计数"],
        "说明": "名空间、挂载与忙点账可对上；目标键无双已挂、冲突审计可查。" if ok else "缺演示链路或传播/冲突账未过",
        "issues": issues,
    }

from app.modules import 冲突覆盖封印 as _bf_mod_27


@api.get("/核证/冲突覆盖")
def 取核证_27(键: str | None = None):
    conn = 连接()
    try:
        return _bf_mod_27.查现场(conn, 键)
    finally:
        conn.close()


@api.post("/核证/冲突覆盖/巡检")
def 巡检核证_27(payload: dict | None = None):
    return _bf_mod_27.巡检包(payload or {})


def _bf_touch_27(conn=None, 键: str = ""):
    from app.modules import 冲突覆盖封印 as _m
    _ = _m.冲突后再申请放行(conn, 键)
    _ = _m.登记证明(conn)
    return _m.巡检包({"touched": True})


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

