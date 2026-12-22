# 服务调研交接（2026-12-22）

什么时候读：只需要服务调研的简短版（行过滤条件、陷阱、关键数量），不想打开完整的 `growth-agent-runtime/docs/services-research.md` 时读。

英文原文：`services-research-handover.md`（AI 只读写英文版）。

文件：`growth-agent-runtime/shops/liberty-dog-spa/services.yaml`、`growth-agent-runtime/docs/services-research.md`（以及 `.zh.md`）。只用了快照和这家店公开的服务菜单页面；没有查 Redshift。只有计数。

- 在用的服务目录：`services.status_name = 'Normal'` = 12 个服务 + 16 个附加项（共 292 个里）。Groom 和 Bath 各分 5 个体重档，另有 2 个固定价的指甲服务。价格只取决于体重；2026-05 以来 98% 的行按标价成交。价格在 2026-02 到 2026-04 之间上调过：更早的价格不要用。
- 已售服务的行筛选条件：`appointment_pet_services` 里 `pet_detail_status_name='Normal'`、`appt_is_block=2`、`appt_is_deprecate=0`（0 = 未作废；`_snapshot_meta` 的说明里没写这一点）。
- 陷阱：两行 "Medicated Chlorhexidine Bath" 是附加项；按名称匹配 `%Bath` 会把它们算成洗澡。
- 线索和合并的记录：直接按 `customer_id` 关联找到 169 个已预约线索（2026-07-17 以来的 ob/if）；跟随 `convert_to_customer_id` 后是 346 个。第 1 块交接记录里说不需要跟随合并，对这一点来说是错的；`core/leads.py` 已经跟随合并了。
- 线索的第一次预约（361 只宠物）：55% 美容，34% 洗澡，11% 只做指甲；由毛发类型和体重决定，和来源无关。
- 员工：洗澡师从不做美容；指甲由洗澡师做；没有哪项服务绑定某个指定的美容师。
- 未成交线索（ob/if 共 232 个）：有宠物档案的 144 个，有体重的 98 个。agent 必须问体重。
- 建议对方案做的修改（尚未采纳）：见调研文档最后一节。
