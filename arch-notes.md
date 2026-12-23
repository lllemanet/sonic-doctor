# Architecture notes

## Fault table

| Fault | Last layer that has the intent | First layer that does not | Daemon between them | Evidence (IDs) | Error log line, if any |
|---|---|---|---|---|---|
| F01 | all | none | none (no stop) | `ev:CONFIG_DB:PORT\|Ethernet8@2026-12-23T13:19:07.664872Z`<br>`ev:ASIC_DB:ASIC_STATE:SAI_OBJECT_TYPE_PORT:oid:0x100000000003c@2026-12-23T13:19:07.727143Z` | none for this change |
| F02 | all | none | none (no stop) | `ev:CONFIG_DB:PORT\|Ethernet8@2026-12-23T13:20:37.349018Z`<br>`ev:ASIC_DB:ASIC_STATE:SAI_OBJECT_TYPE_PORT:oid:0x100000000003c@2026-12-23T13:20:37.407923Z` | none for this change |
| F03 | all (the removal) | none | none (no stop) | `ev:CONFIG_DB:INTERFACE\|Ethernet8\|10.10.8.1/31@2026-12-23T13:22:06.889380Z`<br>`ev:APPL_DB:INTF_TABLE:Ethernet8:10.10.8.1/31@2026-12-23T13:22:06.906966Z`<br>`ev:SAIREDIS_REC:r\|SAI_OBJECT_TYPE_ROUTE_ENTRY:{"dest":"10.10.8.1/32","switch_id":"oid:0x21000000000000","vr":"oid:0x3000000000002"}@2026-12-23T13:21:51.767354Z` | none for this change |
| F04 | all (the removal) | none | none (no stop) | `ev:CONFIG_DB:KEYS_VLAN*@2026-12-23T13:23:38.462688Z`<br>`ev:ASIC_DB:KEYS_ASIC_STATE:SAI_OBJECT_TYPE_VLAN*@2026-12-23T13:23:38.553491Z`<br>`ev:SAIREDIS_REC:r\|SAI_OBJECT_TYPE_VLAN_MEMBER:oid:0x2700000000060c@2026-12-23T13:23:23.339632Z` | ERR `setHostIntfsStripTag` Failed (side noise) |
| F05 | APPL_DB `ROUTE_TABLE:192.0.2.0/24` | ASIC_DB route entry | routeorch* | `ev:APPL_DB:ROUTE_TABLE:192.0.2.0/24@2026-12-23T13:25:10.223318Z`<br>`ev:ASIC_DB:KEYS_*ROUTE_ENTRY*192.0.2.0/24*@2026-12-23T13:25:10.238618Z` | none |
| F06 | CONFIG_DB `PORT\|Ethernet8` | APPL_DB `PORT_TABLE` (mtu) | portmgrd | `ev:CONFIG_DB:PORT\|Ethernet8@2026-12-23T13:26:39.051964Z`<br>`ev:APPL_DB:PORT_TABLE:Ethernet8@2026-12-23T13:26:39.068113Z`<br>`ev:SYSLOG:swss#portmgrd@2026-12-23T13:26:24.041159Z`<br>`ev:SYSLOG:swss#supervisord@2026-12-23T13:26:24.041217Z` | WARNING `setPortMtu ... netdev failed` |
| F07 | all (**no stop**) | none | none (no stop) | `ev:CONFIG_DB:PORT\|Ethernet8@2026-12-23T13:28:08.149539Z`<br>`ev:ASIC_DB:ASIC_STATE:SAI_OBJECT_TYPE_PORT:oid:0x100000000003c@2026-12-23T13:28:08.215019Z`<br>`ev:SAIREDIS_REC:s\|SAI_OBJECT_TYPE_PORT:oid:0x100000000003c@2026-12-23T13:27:53.137592Z` | none for this change |
| F08 | CONFIG_DB `PORT_QOS_MAP\|Ethernet8` | ASIC_DB (no QoS map object) | qosorch* | `ev:CONFIG_DB:PORT_QOS_MAP\|Ethernet8@2026-12-23T13:35:03.457005Z`<br>`ev:SWSS_REC:PORT_QOS_MAP\|Ethernet8@2026-12-23T13:34:48.364003Z`<br>`ev:ASIC_DB:KEYS_ASIC_STATE:SAI_OBJECT_TYPE_QOS_MAP:*@2026-12-23T13:35:03.523538Z` | none |
| F09 | CONFIG_DB `PORT\|Ethernet8` | APPL_DB `PORT_TABLE` (mtu) | portmgrd (stopped) | `ev:CONFIG_DB:PORT\|Ethernet8@2026-12-23T13:31:07.543589Z`<br>`ev:APPL_DB:PORT_TABLE:Ethernet8@2026-12-23T13:31:07.558555Z` | none |
| F10 | CONFIG_DB `PORT\|Ethernet8` | APPL_DB `PORT_TABLE` (mtu) | portmgrd (swss stopped) | `ev:CONFIG_DB:PORT\|Ethernet8@2026-12-23T13:32:58.688828Z`<br>`ev:APPL_DB:PORT_TABLE:Ethernet8@2026-12-23T13:32:58.710050Z` | none that names the cause |

`*` = inferred: no log line or record names this daemon. Line numbers below are in `evals/evidence/<fault>.txt`.

### Evidence per row

- **F01** (admin down). CONFIG 175, APPL 189, STATE 208, ASIC `ADMIN_STATE=false` 228, `differs` empty 237. portmgrd logs it at 368, orchagent (portsorch) at 378.
- **F02** (MTU 1500). CONFIG 179, APPL 193, STATE 209, ASIC 1522 at 227. sairedis sets port MTU 1522 (577) and router interface MTU 1500 (581). portmgrd 378, orchagent 403.
- **F03** (IP removed). `exists: false` in CONFIG 299, APPL 305, STATE 311. sairedis removes the `10.10.8.1/32` route (601) and the `10.10.8.0/31` subnet route (605). orchagent removes the IP2me route (376). The router interface stays (319-327) because the default `10.0.0.4/31` is still on the port (`F02.txt:438`). intfmgrd* and intfsorch are the writers; intfmgrd logs nothing.
- **F04** (left VLAN). Only `VLAN|Vlan100` remains in CONFIG (384), `VLAN_TABLE` in APPL (404) and STATE (427), and two VLAN objects with no member in ASIC (447-448). Before the fault the member was in all four (103, 131, 162, 205). APPL delete at 876, SAI member remove at 1023, orchagent at 850. vlanmgrd* writes APPL_DB. The ERR lines at 753 and 748 appear during a change that succeeded, so they are not the fault. The setup also removed `10.0.0.6/31` from Ethernet12.
- **F05** (next hop unresolved). CONFIG 389-396, APPL 404-410, ASIC key list empty 418. FRR shows the route (426-429), the kernel neighbor is `FAILED` (434). sairedis has no create for the route since inject (only a `get`, line 666 of the file). bgpcfgd logs the config (461-476). The path is bgpcfgd, FRR, fpmsyncd*, APPL_DB, routeorch*. routeorch logs this only at INFO ("Failed to get next hop ..., resolving neighbor", `routeorch.cpp`), which syslog here does not carry.
- **F06** (MTU 99999). `differs` shows CONFIG 99999 against 9100 below (239-244). portmgrd's `ip link set` fails (278), and the kernel reason is at 288 (severity INFO, from supervisord). swss.rec has no `mtu` record after inject, only `speed` and `admin_status` (372, 376). Line 283 says `Configure Ethernet8 MTU to 99999` even though it failed: `portmgr.cpp` logs it without checking the result.
- **F07** (speed 12345). **No stop.** CONFIG 181, APPL 195, ASIC 226, sairedis set at 522, orchagent 276, `differs` empty 238. STATE_DB has `supported_speeds: ""` (211), and `portsorch.cpp` (`isSpeedSupported`) accepts any speed when that list is empty. The repeated `SAI_API_HOSTIF` ERR (332) is the same message as in other runs.
- **F08** (missing QoS map). CONFIG binding 279, no `DSCP_TO_TC_MAP` keys (286), swss.rec shows orchagent took the entry (295), no ASIC QoS map object (309), no syslog match (303). There is no APPL_DB step: qosorch reads CONFIG_DB directly. The port's ASIC attributes (256-262) hold no QoS map either.
- **F09** (portmgrd stopped). `differs` CONFIG 9000 against 9100 (241-245), `portmgrd STOPPED` (262), swss container up (254). No ERR or Ethernet8 line about the change.
- **F10** (swss stopped). `differs` CONFIG 1500 against 9100 (240-245), only `database` is up (251-252), swss.rec is empty (591). APPL_DB and ASIC_DB still hold the old values although nothing maintains them. The `Skipping non-existent interface: Ethernet8` lines (578, 583) are a symptom, and the dockerd error (550) was caused by our own `docker exec`.

### Which faults leave no error in any log?

F05, F08 and F09 leave no error or warning at all. F01, F02, F03 and F07 also have no error for the change; their logs only show it being applied, and the `SAI_API_HOSTIF` ERR in their logs is repeated background noise. F10 has no line that states "swss is stopped, so your change was not applied" in the captured window. F06 is the only one with a useful message, and it is a WARNING, so a search for ERR misses it. F05, F08 and F09 are the strongest argument for `trace` and for process checks.

### Which faults does orchagent keep retrying?

F05 and F08, both from the source and not from anything seen on the switch. `routeorch.cpp` asks neighorch to resolve the next hop and returns `false`, and `qosorch.cpp` returns `task_need_retry` for a map that does not exist. From outside, both look the same: the entry was recorded once in swss.rec, it is absent from ASIC_DB, and nothing repeats in any log. F06 is not retried (portmgrd drops the entry after the failed command). F09 and F10 are not orchagent retries: nothing reached APPL_DB. Whether they apply on restart was not tested.

### Where did the HLD and the VM disagree?

This compares the VM with the guide's hypotheses and the 202605 source. I did not re-read the HLDs, and there is no `notes.md` with reading answers to compare against.

- F07: the guide expected a stop at portsorch or SAI. There is none. This is a vs-platform quirk (empty supported-speed list).
- F06: the guide left the layer open. It stops in portmgrd, at the Linux netdev, before portsorch or SAI. This is real code behavior, not a doc gap that I can show.
- F04: `setHostIntfsStripTag` errors on a successful change look like a vs-platform quirk (inferred from the `SAI_API_HOSTIF` failures).

### Which faults would look the same on real Broadcom hardware?

All of this is inferred, since no hardware was tested.

- Same: F01 to F05, F08, F09, F10. They depend on SONiC daemons and the DB pipeline, not on what SAI accepts.
- VS only: F07. With a real supported-speed list, `portsorch.cpp` logs ERROR `Unsupported port ... speed` and does not retry. Mark it in `evals/cases.json`, with stage `config` on VS.
- Partly platform-dependent: F06. The limit that rejected 99999 is the netdev's maximum, which belongs to the platform's netdev driver. The same value should fail on hardware, but a smaller invalid value might pass on one platform and not on the other.
