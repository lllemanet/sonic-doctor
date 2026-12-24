# try_tools.py
import asyncio

from mcp import Client

from sonic_doctor.mcp_server import mcp


async def main():
    async with Client(mcp) as c:
        print([t.name for t in (await c.list_tools()).tools])
        for name, args in [
            # ("db_get",   {"db": "CONFIG_DB", "key": "PORT|Ethernet8"}),
            # ("db_get",   {"db": "CONFIG_DB", "key": "PORT:Ethernet8"}),   # wrong separator
            # ("db_keys",  {"db": "APPL_DB", "pattern": "INTF_TABLE:*"}),
            # ("show",     {"cmd": "show version; sudo reboot"}),           # must be refused
            ("log_tail", {"lines": 5, "contains": "portmgrd"}),
            # ("db_keys",  {"db": "ASIC_DB", "pattern": "*PORT*"}),
            ("trace",  {"kind": "port", "port": "Ethernet8"}),
            # ("db_get",  {"db": "ASIC_DB", "key": "VIDTORID"}),
        ]:
            r = await c.call_tool(name, args)
            out = r.structured_content if r.structured_content is not None \
                  else "".join(getattr(c, "text", "") for c in r.content)
            print(name, args, "ERROR" if r.is_error else "", "->", out)

asyncio.run(main())