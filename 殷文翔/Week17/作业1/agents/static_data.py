"""电商客服系统静态数据（商品、优惠、订单物流、退换货、售后知识库与网点）。"""

from __future__ import annotations

# =========================
# 1. 售前：商品库与优惠活动
# =========================
PRODUCTS: list[dict] = [
    {
        "product_id": "P1001",
        "name": "极光轻薄鹅绒羽绒服（男女同款）",
        "category": "服饰",
        "price": 499,
        "original_price": 699,
        "colors": ["曜石黑", "米白色", "雾霾蓝"],
        "specs": {
            "填充物": "90%白鹅绒",
            "充绒量": "140g（L码）",
            "蓬松度": "750+",
            "面料": "防风防泼水锦纶",
            "适用温度": "-10℃ ~ 10℃",
        },
        "highlights": "轻量保暖不臃肿，可收纳成便携小包，支持3期免息。",
        "inventory": {
            "S": 18,
            "M": 32,
            "L": 25,
            "XL": 9,
            "XXL": 0,
        },
        "size_guide": [
            {"size": "S", "height_cm": (155, 165), "weight_kg": (45, 55)},
            {"size": "M", "height_cm": (165, 173), "weight_kg": (55, 65)},
            {"size": "L", "height_cm": (172, 180), "weight_kg": (65, 75)},
            {"size": "XL", "height_cm": (178, 186), "weight_kg": (75, 88)},
            {"size": "XXL", "height_cm": (184, 192), "weight_kg": (88, 100)},
        ],
    },
    {
        "product_id": "P1002",
        "name": "静界 Pro 主动降噪蓝牙耳机",
        "category": "数码",
        "price": 329,
        "original_price": 459,
        "colors": ["曜石黑", "云雾白", "冰川蓝"],
        "specs": {
            "降噪深度": "-48dB 混合主动降噪",
            "蓝牙版本": "蓝牙 5.4（支持双设备连接）",
            "续航": "单次 9 小时 / 搭配充电仓 40 小时",
            "防水等级": "IPX5 生活防水",
            "接口": "USB-C 快充（充电10分钟听歌2小时）",
        },
        "highlights": "通勤地铁降噪效果优秀，支持通透模式与低延迟游戏模式。",
        "inventory": {
            "曜石黑": 45,
            "云雾白": 16,
            "冰川蓝": 7,
        },
        "size_guide": [],
    },
    {
        "product_id": "P1003",
        "name": "智净 X8 全能扫拖一体机器人",
        "category": "家电",
        "price": 2199,
        "original_price": 2799,
        "colors": ["星耀白", "深空灰"],
        "specs": {
            "吸力": "8500Pa 飓风吸力",
            "导航": "LDS 激光雷达 + 3D结构光避障",
            "基站功能": "自动集尘、自动洗拖布、45℃热风烘干",
            "越障高度": "20mm",
            "水箱容量": "基站 4L 清水箱 / 3.5L 污水箱",
        },
        "highlights": "适合 80~180㎡ 家庭，支持米家/专属 App 定时清扫与分区禁区。",
        "inventory": {
            "星耀白": 12,
            "深空灰": 5,
        },
        "size_guide": [],
    },
    {
        "product_id": "P1004",
        "name": "极客 K87 三模无线机械键盘",
        "category": "数码",
        "price": 259,
        "original_price": 329,
        "colors": ["复古灰白", "暗夜紫"],
        "specs": {
            "配列": "87 键紧凑配列",
            "连接方式": "蓝牙 5.0 / 2.4G 无线 / Type-C 有线三模",
            "结构": "Gasket 消音结构 + 全键热插拔",
            "电池": "4000mAh 锂电池",
            "兼容系统": "Windows / macOS 一键切换",
        },
        "highlights": "办公与游戏兼顾，支持自主更换轴体，附赠拔键器与防尘盖。",
        "inventory": {
            "红轴": 28,
            "茶轴": 19,
            "静音轴": 6,
        },
        "size_guide": [],
    },
]

COUPONS: list[dict] = [
    {
        "code": "NEW20",
        "name": "新人专享满减券",
        "min_spend": 100,
        "discount": 20,
        "discount_rate": None,
        "applicable_categories": ["服饰", "数码", "家电"],
        "expire_date": "2026-12-31",
        "rule": "新注册用户首单可用，不可与其他满减券叠加。",
    },
    {
        "code": "SAVE40",
        "name": "冬季跨店满减券",
        "min_spend": 300,
        "discount": 40,
        "discount_rate": None,
        "applicable_categories": ["服饰", "数码", "家电"],
        "expire_date": "2026-12-20",
        "rule": "满300元立减40元，全店通用，可叠加店铺免息活动。",
    },
    {
        "code": "SAVE120",
        "name": "数码家电大额券",
        "min_spend": 1500,
        "discount": 120,
        "discount_rate": None,
        "applicable_categories": ["数码", "家电"],
        "expire_date": "2026-12-25",
        "rule": "仅限数码、家电品类满1500元使用，不可与 SAVE40 同时使用。",
    },
    {
        "code": "VIP95",
        "name": "超级会员 95 折券",
        "min_spend": 0,
        "discount": 0,
        "discount_rate": 0.95,
        "max_discount": 150,
        "applicable_categories": ["服饰", "数码", "家电"],
        "expire_date": "2026-12-31",
        "rule": "会员无门槛95折，单笔最高抵扣150元。",
    },
]

PROMOTIONS: dict = {
    "current_campaign": "2026 冬季暖心大促（12月1日 - 12月20日）",
    "highlights": [
        "全场包邮，实付满99元赠送运费险。",
        "单笔满300元可领 SAVE40 立减40元，数码家电满1500元可领 SAVE120 立减120元。",
        "下单支持微信支付、支付宝、银行卡及花呗/白条3期免息。",
        "每日16:00前付款订单当日发出，16:00后次日发出。",
    ],
    "order_steps": "选择商品规格/尺码 -> 点击【加入购物车】或【立即购买】 -> 结算页勾选可用优惠券并确认收货地址 -> 完成支付即可。",
}


# =========================
# 2. 物流：订单与快递轨迹
# =========================
ORDERS: dict[str, dict] = {
    "ORD20261201001": {
        "order_id": "ORD20261201001",
        "customer_name": "张先生",
        "phone_last4": "8812",
        "product_id": "P1001",
        "product_name": "极光轻薄鹅绒羽绒服（男女同款）",
        "sku": "曜石黑 / L码",
        "paid_amount": 459,
        "status": "已发货",
        "order_time": "2026-12-01 10:15",
        "ship_time": "2026-12-01 15:20",
        "signed_time": None,
        "carrier": "顺丰速运",
        "tracking_no": "SF1029384756",
        "address": "上海市浦东新区张江路88号",
        "has_freight_insurance": True,
    },
    "ORD20261205002": {
        "order_id": "ORD20261205002",
        "customer_name": "李女士",
        "phone_last4": "3409",
        "product_id": "P1002",
        "product_name": "静界 Pro 主动降噪蓝牙耳机",
        "sku": "云雾白",
        "paid_amount": 289,
        "status": "待发货",
        "order_time": "2026-12-09 01:30",
        "ship_time": None,
        "estimated_ship_time": "2026-12-09 18:00前",
        "signed_time": None,
        "carrier": "待分配",
        "tracking_no": None,
        "address": "北京市海淀区中关村大街18号",
        "has_freight_insurance": True,
    },
    "ORD20261125003": {
        "order_id": "ORD20261125003",
        "customer_name": "王先生",
        "phone_last4": "6621",
        "product_id": "P1003",
        "product_name": "智净 X8 全能扫拖一体机器人",
        "sku": "星耀白",
        "paid_amount": 2079,
        "status": "已签收",
        "order_time": "2026-11-25 09:40",
        "ship_time": "2026-11-25 14:10",
        "signed_time": "2026-11-27 11:05",
        "carrier": "京东物流",
        "tracking_no": "JD0088123456",
        "address": "广州市天河区体育西路101号",
        "has_freight_insurance": True,
    },
    "ORD20261207004": {
        "order_id": "ORD20261207004",
        "customer_name": "陈女士",
        "phone_last4": "9150",
        "product_id": "P1004",
        "product_name": "极客 K87 三模无线机械键盘",
        "sku": "复古灰白 / 红轴",
        "paid_amount": 239,
        "status": "派送异常",
        "order_time": "2026-12-06 20:10",
        "ship_time": "2026-12-07 09:30",
        "signed_time": None,
        "carrier": "中通快递",
        "tracking_no": "ZTO7823456190",
        "address": "杭州市西湖区文三路260号",
        "has_freight_insurance": True,
    },
    "ORD20261120005": {
        "order_id": "ORD20261120005",
        "customer_name": "赵先生",
        "phone_last4": "5510",
        "product_id": "P1001",
        "product_name": "极光轻薄鹅绒羽绒服（男女同款）",
        "sku": "米白色 / M码",
        "paid_amount": 459,
        "status": "已签收",
        "order_time": "2026-11-20 12:00",
        "ship_time": "2026-11-20 15:40",
        "signed_time": "2026-11-22 16:30",
        "carrier": "顺丰速运",
        "tracking_no": "SF1099887766",
        "address": "深圳市南山区科技园南区12号",
        "has_freight_insurance": True,
    },
}

LOGISTICS_TRACKING: dict[str, dict] = {
    "SF1029384756": {
        "tracking_no": "SF1029384756",
        "order_id": "ORD20261201001",
        "carrier": "顺丰速运",
        "courier_phone": "95338（派件员周师傅 138-0013-8821）",
        "current_status": "派送中",
        "estimated_delivery": "2026-12-09 18:00前",
        "events": [
            {"time": "2026-12-01 15:20", "desc": "【苏州仓】商品已出库，顺丰已揽收"},
            {"time": "2026-12-02 02:45", "desc": "快件到达【上海浦东中转场】"},
            {"time": "2026-12-09 08:15", "desc": "【上海浦东张江网点】派件员周师傅正在派送中，请保持电话畅通"},
        ],
    },
    "JD0088123456": {
        "tracking_no": "JD0088123456",
        "order_id": "ORD20261125003",
        "carrier": "京东物流",
        "courier_phone": "950616（派件员林师傅 139-2211-4433）",
        "current_status": "已签收",
        "estimated_delivery": "已送达",
        "events": [
            {"time": "2026-11-25 14:10", "desc": "【东莞一号仓】已打包出库"},
            {"time": "2026-11-26 19:30", "desc": "快件到达【广州天河分拣中心】"},
            {"time": "2026-11-27 11:05", "desc": "已签收，签收人：本人签收"},
        ],
    },
    "ZTO7823456190": {
        "tracking_no": "ZTO7823456190",
        "order_id": "ORD20261207004",
        "carrier": "中通快递",
        "courier_phone": "95311",
        "current_status": "派送异常（中转滞留）",
        "estimated_delivery": "核实中，预计催派后24小时内更新",
        "events": [
            {"time": "2026-12-07 09:30", "desc": "【义乌仓】已揽收"},
            {"time": "2026-12-07 21:10", "desc": "快件到达【杭州转运中心】"},
            {"time": "2026-12-09 09:00", "desc": "异常提示：包裹在【杭州转运中心】滞留超过48小时，可发起催派或核查"},
        ],
    },
    "SF1099887766": {
        "tracking_no": "SF1099887766",
        "order_id": "ORD20261120005",
        "carrier": "顺丰速运",
        "courier_phone": "95338",
        "current_status": "已签收",
        "estimated_delivery": "已送达",
        "events": [
            {"time": "2026-11-20 15:40", "desc": "【苏州仓】已揽收"},
            {"time": "2026-11-22 16:30", "desc": "已签收，签收人：前台代收"},
        ],
    },
}

EXPEDITE_RECORDS: list[dict] = []


# =========================
# 3. 退换货：政策、地址与工单
# =========================
RETURN_POLICY: dict = {
    "no_reason_return": "签收次日起 7 天内支持无理由退换货（商品吊牌完整、未经洗涤、不影响二次销售；数码产品未激活或非人为损坏）。",
    "quality_exchange": "签收后 15 天内如出现非人为质量问题，支持免费退货或免费换新，往返运费由商家承担。",
    "freight_insurance": "本单若包含运费险，在退换货审核通过并填回退货物流单号、仓库确认签收后，保险公司将在 72 小时内自动赔付首重运费（最高 12 元）至原支付账户。",
    "refund_timeline": "仓库收到退回包裹并验收无误后，1~3 个工作日内按原支付渠道退回款项（未发货订单取消则实时/2小时内原路退回）。",
    "exchange_timeline": "仓库签收旧件并质检通过后，24 小时内发出全新换货商品并同步新快递单号。",
}

RETURN_WAREHOUSE: dict = {
    "receiver": "八斗电商售后退货组",
    "phone": "400-880-6688 转 2",
    "address": "江苏省苏州市昆山市花桥镇电商物流园 B区 3号仓",
    "notes": "请勿使用到付或平邮；寄回时请在包裹内附纸条写明【订单号 + 退换货工单号 + 联系电话】，并在系统填写退回单号以便触发运费险理赔。",
}

RETURN_TICKETS: dict[str, dict] = {
    "RET20261202001": {
        "ticket_id": "RET20261202001",
        "order_id": "ORD20261120005",
        "type": "退货退款",
        "reason": "尺码偏小",
        "status": "退款处理中（仓库已验收通过）",
        "refund_amount": 459,
        "freight_insurance_status": "已触发理赔，预计 24 小时内赔付 12 元至原支付账户",
        "created_at": "2026-12-02 14:20",
        "updated_at": "2026-12-08 16:00",
    }
}


# =========================
# 4. 售后：说明书、保修、网点、发票与配件
# =========================
MANUALS_KB: list[dict] = [
    {
        "product_id": "P1001",
        "product_name": "极光轻薄鹅绒羽绒服（男女同款）",
        "topics": ["洗涤", "保养", "钻绒", "收纳", "清洗"],
        "guide": (
            "1. 洗涤方式：建议使用 30℃ 以下温水配合中性羽绒服洗涤剂轻柔手洗，切勿干洗、漂白或强力拧干。\n"
            "2. 晾晒方式：洗后平铺阴干，八成干时轻拍恢复蓬松，避免暴晒。\n"
            "3. 轻微钻绒处理：高密防绒面料偶有细小绒丝钻出属正常现象，请从面料背面轻轻拽回，不要直接拔出以免扩大针孔。"
        ),
    },
    {
        "product_id": "P1002",
        "product_name": "静界 Pro 主动降噪蓝牙耳机",
        "topics": ["配对", "蓝牙", "连接", "重置", "单耳无声", "降噪", "通透", "充电"],
        "guide": (
            "1. 首次配对：打开充电仓盖，指示灯白灯快闪即进入配对模式，在手机蓝牙中搜索【JingJie Pro】连接。\n"
            "2. 降噪切换：长按右耳触控区 2 秒，依次循环切换【深度降噪 -> 通透模式 -> 关闭】。\n"
            "3. 单耳无声/连不上排查：将双耳放回充电仓保持开盖，长按仓底功能键 10 秒至红白灯交替闪烁完成恢复出厂设置，然后删除手机旧配对记录重新连接。\n"
            "4. 充电异常：请用干棉签清理耳机底部金属触点与仓内顶针，并使用 5V/1A 或标准 USB-C 充电器充电。"
        ),
    },
    {
        "product_id": "P1003",
        "product_name": "智净 X8 全能扫拖一体机器人",
        "topics": ["建图", "回充", "报错", "E03", "主刷", "滤网", "漏水", "App", "配网"],
        "guide": (
            "1. 首次配网与建图：长按机身【电源键+回充键】3 秒听到语音提示后，在 App 中连接 2.4GHz Wi-Fi（暂不支持纯 5GHz），打开房门并清理地面电线后启动快速建图。\n"
            "2. 报错 E03（主刷缠绕）：翻转机身，按压主刷盖板卡扣取出主刷，使用附赠清理刀剪除缠绕毛发后装回即可。\n"
            "3. 无法回充：请确保基站两侧留出 0.5 米、前方留出 1.5 米无遮挡空间，并擦拭主机前方红外传感器。\n"
            "4. 耗材保养：建议每 2 周清洗一次尘盒滤网（彻底晾干再装回），每 3~6 个月更换一次边刷与拖布。"
        ),
    },
    {
        "product_id": "P1004",
        "product_name": "极客 K87 三模无线机械键盘",
        "topics": ["三模", "蓝牙", "2.4G", "Mac", "Windows", "按键无反应", "充电", "快捷键"],
        "guide": (
            "1. 模式切换：拨动顶部开关选择 BT（蓝牙）/ 2.4G / USB（有线）。蓝牙模式下长按 Fn+1/2/3 三秒可配对 3 台设备，短按切换。\n"
            "2. 系统切换：短按 Fn+A 切换 Windows 布局，Fn+S 切换 macOS 布局。\n"
            "3. 电量查看：无线模式下按 Fn+BackSpace，数字区亮灯比例即代表剩余电量；电量低于 15% 时空格键红灯慢闪。\n"
            "4. 单个按键无反应：该键盘支持热插拔，可用拔轴器取下异常轴体检查底部两根金属针脚是否弯折，掰直后重新垂直插入。"
        ),
    },
]

WARRANTY_POLICY: dict = {
    "服饰": "自签收日起 30 天内如出现开线、拉链损坏等工艺质量问题，提供免费维修或换新。",
    "数码": "自签收日起享 1 年全国联保（耳机、键盘主体），非人为损坏免费维修或换新；数据线/耳帽等耗材享 3 个月质保。",
    "家电": "自签收日起整机保修 2 年，核心风机/电机保修 3 年；支持上门取件或寄修，保修期内免收人工费与配件费。",
}

SERVICE_CENTERS: list[dict] = [
    {
        "city": "北京",
        "name": "北京中关村官方授权服务中心",
        "address": "北京市海淀区丹棱街6号中关村金融大厦一层108室",
        "phone": "010-82601100",
        "hours": "周一至周日 09:30 - 18:30",
        "supported_categories": ["数码", "家电"],
    },
    {
        "city": "上海",
        "name": "上海徐汇官方授权服务中心",
        "address": "上海市徐汇区漕溪北路88号圣爱大厦二层205室",
        "phone": "021-64272200",
        "hours": "周一至周日 09:30 - 18:30",
        "supported_categories": ["数码", "家电", "服饰"],
    },
    {
        "city": "广州",
        "name": "广州天河官方授权服务中心",
        "address": "广州市天河区天河路208号粤海天河城写字楼502室",
        "phone": "020-85593300",
        "hours": "周一至周日 10:00 - 19:00",
        "supported_categories": ["数码", "家电"],
    },
    {
        "city": "深圳",
        "name": "深圳南山官方授权服务中心",
        "address": "深圳市南山区深南大道9668号大冲商务中心C座301",
        "phone": "0755-86604400",
        "hours": "周一至周日 09:30 - 18:30",
        "supported_categories": ["数码", "家电"],
    },
    {
        "city": "杭州",
        "name": "杭州西湖官方授权服务中心",
        "address": "杭州市西湖区文三路478号华星时代广场A座106室",
        "phone": "0571-88905500",
        "hours": "周一至周六 09:30 - 18:00",
        "supported_categories": ["数码", "家电"],
    },
]

ACCESSORY_CATALOG: dict[str, dict] = {
    "P1002": {
        "充电线": {"price": 19, "warranty_free": True},
        "硅胶耳帽套装": {"price": 15, "warranty_free": True},
        "单耳补配": {"price": 129, "warranty_free": False},
    },
    "P1003": {
        "边刷（一对）": {"price": 29, "warranty_free": True},
        "主刷": {"price": 49, "warranty_free": False},
        "尘盒滤网（2个装）": {"price": 39, "warranty_free": False},
        "拖布（2片装）": {"price": 25, "warranty_free": True},
    },
    "P1004": {
        "2.4G无线接收器": {"price": 25, "warranty_free": True},
        "Type-C编织数据线": {"price": 19, "warranty_free": True},
        "拔键拔轴器": {"price": 9, "warranty_free": True},
    },
}

INVOICE_RECORDS: dict[str, dict] = {}
ACCESSORY_REQUESTS: list[dict] = []
