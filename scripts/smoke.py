from sonic_doctor.llm import complete

tools = [{"name": "db_get", "description": "Read one SONiC redis key.",
          "schema": {"type": "object",
                     "properties": {"db": {"type": "string"}, "key": {"type": "string"}},
                     "required": ["db", "key"]}}]
r = complete("You diagnose SONiC switches. Use tools to read state.",
             [{"role": "user", "content": "What MTU is configured on Ethernet8?"}],
             tools, tag="smoke")
print(r.tool_calls)   # expect: db_get(db='CONFIG_DB', key='PORT|Ethernet8')