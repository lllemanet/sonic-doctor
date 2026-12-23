# keymap.py: one object, its key in each layer
# CONFIG_DB and STATE_DB join with "|", APPL_DB with ":" (no leading table prefix in the key).
# ASIC_DB keys use OIDs, not names; the name -> OID lookup is a Day 2 task:
#   port: COUNTERS_PORT_NAME_MAP; RIF: SAI_ROUTER_INTERFACE_ATTR_PORT_ID.
KEYMAP = {
    "intf_ip": {   # params: port, prefix
        "CONFIG_DB": "INTERFACE|{port}|{prefix}",
        "APPL_DB":   "INTF_TABLE:{port}:{prefix}",
        "STATE_DB":  "INTERFACE_TABLE|{port}|{prefix}",
    },
    "port": {      # params: port
        "CONFIG_DB": "PORT|{port}",
        "APPL_DB":   "PORT_TABLE:{port}",
        "STATE_DB":  "PORT_TABLE|{port}",
    },
}


def key(obj: str, layer: str, **params) -> str:
    return KEYMAP[obj][layer].format(**params)
