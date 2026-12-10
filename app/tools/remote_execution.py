"""Send one reviewed source operation to an explicitly pinned sandbox worker."""
import asyncio
import base64
import binascii

import httpx

from app.tools import mcp_transport as transport
from app.tools.registry import ToolFailure

WIRE_LIMIT = 24 * 1024
OUTPUT_LIMIT = 16 * 1024


async def run(settings, program, *, shell, payload=b""):
    target = settings.remote_sandbox_url
    try:
        async with asyncio.timeout(10):
            url = transport.approved_endpoint(target,(target,))
            if url.path != "/execute":
                raise ToolFailure("Configure the exact remote sandbox /execute URL.")
            address = await transport.pin_address(url)
            async with httpx.AsyncClient(transport=transport.EndpointTransport(url,address,max_wire=WIRE_LIMIT),
                                         trust_env=False,follow_redirects=False) as client:
                body = {"source":program.decode("utf-8"),"language":"shell" if shell else "python"}
                if payload:
                    body["stdin"] = base64.b64encode(payload).decode("ascii")
                response = await client.post(url,json=body,
                                             headers={"Authorization":"Bearer "+settings.remote_sandbox_token.get_secret_value()})
    except (TimeoutError,httpx.TimeoutException):
        raise ToolFailure("The remote sandbox exceeded its request deadline.") from None
    except (httpx.HTTPError,transport.ConnectionError,UnicodeError):
        raise ToolFailure("The pinned remote sandbox could not be reached or rejected the connection.") from None
    if response.status_code == 401:
        raise ToolFailure("The remote sandbox rejected its dedicated credential.")
    if response.status_code == 409:
        raise ToolFailure("The remote sandbox is busy. Start a new request when it is available.")
    if not 200<=response.status_code<300:
        raise ToolFailure(f"The remote sandbox could not run the reviewed program (HTTP {response.status_code}).")
    try:
        payload = response.json()
        if not isinstance(payload,dict) or set(payload)!={"stdout"}:
            raise ValueError()
        output = base64.b64decode(payload["stdout"],validate=True)
        if len(output)>OUTPUT_LIMIT:
            raise ValueError()
    except (ValueError,TypeError,binascii.Error,RecursionError):
        raise ToolFailure("The remote sandbox returned invalid or oversized output.") from None
    return output
