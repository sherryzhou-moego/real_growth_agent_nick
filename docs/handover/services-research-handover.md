# Services research hand-over (2026-12-22)

Read this when you need the short version of the services research (row filters, traps, key counts) without opening the full `growth-agent-runtime/docs/services-research.md`.

Files: `growth-agent-runtime/shops/liberty-dog-spa/services.yaml`, `growth-agent-runtime/docs/services-research.md` (+ `.zh.md`). Snapshot and the shop's public menu page only; Redshift not queried. Counts only.

- Active catalog: `services.status_name = 'Normal'` = 12 services + 16 add-ons (of 292). Groom and Bath in 5 weight bands, 2 flat nail services. Price depends on weight only; 98% of rows at list since 2026-05. Prices rose 2026-02 to 2026-04: ignore earlier prices.
- Row filter for sold services: `appointment_pet_services` with `pet_detail_status_name='Normal'`, `appt_is_block=2`, `appt_is_deprecate=0` (0 = not deprecated; the `_snapshot_meta` note does not say this).
- Trap: the two "Medicated Chlorhexidine Bath" rows are add-ons; a name match on `%Bath` counts them as baths.
- Leads and merged records: a plain `customer_id` join finds 169 booked leads (ob/if since 2026-07-17); following `convert_to_customer_id` finds 346. The piece-1 note that says no merge is needed is wrong for this; `core/leads.py` already follows the merge.
- First appointment of leads (361 pets): 55% groom, 34% bath, 11% nails only; driven by coat type and weight, not by source.
- Staff: bathers never do grooms; nails go to bathers; no service is tied to a named groomer.
- Open leads (232 for ob/if): pet on file 144, weight 98. The agent must ask the weight.
- Plan changes proposed (not applied): see the last section of the research doc.
