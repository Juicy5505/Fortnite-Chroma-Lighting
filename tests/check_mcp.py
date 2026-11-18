import asyncio
import json
from pathlib import Path
import sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT=Path(__file__).resolve().parents[1]
async def main():
    params=StdioServerParameters(command=sys.executable,args=[str(ROOT/'runtime'/'server.py')])
    async with stdio_client(params) as (read,write):
        async with ClientSession(read,write) as session:
            initialized=await session.initialize()
            tools=(await session.list_tools()).tools
            assert len(tools)==14, [t.name for t in tools]
            layouts=next(t for t in tools if t.name=='razer_get_device_layouts')
            assert layouts.annotations.readOnlyHint is True
            control=next(t for t in tools if t.name=='razer_control_lighting')
            assert 'MiddleMouse' in json.dumps(control.inputSchema)
            for setting in ('dj_scale','dj_decay','dj_background'):
                assert setting in control.inputSchema['properties']
            results={}
            for name in ('razer_list_effects','razer_list_chroma_apps','razer_get_status','razer_get_device_layouts'):
                result=await session.call_tool(name,{})
                assert not result.isError, result
                results[name]=result.structuredContent or json.loads(result.content[0].text)
            effect_data=results['razer_list_effects']
            assert len(effect_data['effects'])==46
            assert 'harvest' in effect_data['effects']
            bad=await session.call_tool('razer_control_lighting',{'action':'effect','effect':'missing'})
            assert bad.isError
            bad_scale=await session.call_tool('razer_control_lighting',{'action':'configure','dj_scale':9})
            assert bad_scale.isError
            receipt={'protocol':initialized.protocolVersion,'tools':[t.name for t in tools],'checks':'stdio init/discovery, middle mouse and DJ settings schema, 46 effects, live app/status diagnostics, invalid effect and out-of-range DJ scale rejected','status':results['razer_get_status']}
            (ROOT/'verification.json').write_text(json.dumps(receipt,indent=2))
            print(json.dumps({'protocol':initialized.protocolVersion,'tools':len(tools),'effects':46,'passed':True,
                              'windows_diagnostics_available':results['razer_get_status']['windows']['available']}))

asyncio.run(main())
