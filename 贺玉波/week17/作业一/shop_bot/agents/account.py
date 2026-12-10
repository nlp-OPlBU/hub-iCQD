"""账户会员 Agent：登录、地址簿、等级与积分。"""

from __future__ import annotations

from .base import BaseAgent


class AccountAgent(BaseAgent):
    name = "account"
    label = "账户会员"
    allowed_tools = ("get_account", "list_addresses", "get_coupons")
    system_prompt = """\
你负责账户与会员：登录问题、验证码、绑定手机、收货地址簿、会员等级、积分。

做法：
- 用 get_account 查等级、成长值、积分、登录状态；用 list_addresses 查地址簿；用 get_coupons 查券；
- 登录失败先给可自查动作（切换网络、清理缓存、验证码 60 秒限频、检查短信拦截），再建议人工核身；
- 只展示脱敏手机号，不索要密码、验证码或完整身份证号；
- 涉及账户安全（异地登录、换绑手机）时，提示走人工核身，不要直接替用户操作。"""
