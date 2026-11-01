"""Independent 27-pool ticket awards and squid point entries."""
from datetime import date
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from .db import SpecialAward, PointLog
from .main import session, admin
from .exchanges import lock_member
from .prizes import award_rules, reserve

router = APIRouter(tags=["独立奖励"])


class AwardInput(BaseModel):
    request_id: str = Field(min_length=8, max_length=64)
    user_id: int
    kind: Literal["pool27", "squid"]
    date: date
    quantity: int = Field(default=1, ge=1, le=20)
    event_type: Literal["regular", "gto"] | None = None

    @model_validator(mode="after")
    def validate_type(self):
        if self.kind == "pool27" and not self.event_type:
            raise ValueError("27收池请选择赛事类型")
        if self.kind == "squid" and self.event_type is not None:
            raise ValueError("鱿鱼奖励无需赛事类型")
        return self


@router.post("/special-awards")
def issue_award(body: AwardInput, db=Depends(session), a=Depends(admin)):
    lock_member(db, body.user_id)
    existing = db.scalar(select(SpecialAward).where(SpecialAward.request_id == body.request_id).with_for_update())
    payload = body.model_dump_json()
    if existing:
        if existing.request_payload != payload or existing.created_by != a.id:
            raise HTTPException(409, "提交标识已用于另一笔奖励，请重新录入")
        return {"id": existing.id, "duplicate": True}
    record = SpecialAward(request_id=body.request_id, request_payload=payload,
        user_id=body.user_id, kind=body.kind, date=body.date,
        quantity=body.quantity, created_by=a.id)
    db.add(record)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "提交标识已被使用，请刷新确认记录")
    remark = f"独立奖励 #{record.id} · {body.date.isoformat()} · "
    if body.kind == "squid":
        db.add(PointLog(user_id=body.user_id, month_key=body.date.strftime("%Y-%m"),
            points_change=body.quantity, source_type="squid",
            remark=remark + f"鱿鱼 {body.quantity} 个，每个1分", operator_id=a.id))
    else:
        rule = award_rules(db)[body.event_type + "_pool27"]
        if rule.quantity <= 0:
            raise HTTPException(422, "27收池奖励已停发，请先调整奖品设置")
        for _ in range(body.quantity * rule.quantity):
            reserve(db, body.user_id, rule.prize_code, a.id,
                remark=remark + f"27收池 {body.quantity} 次")
    db.commit()
    return {"id": record.id, "duplicate": False}
