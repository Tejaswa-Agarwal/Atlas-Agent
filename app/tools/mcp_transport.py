"""Bounded I/O for the optional MCP SDK. Deployment configuration grants egress and local mounts."""
import asyncio
from contextlib import asynccontextmanager
import ctypes
from datetime import timedelta
import errno
from importlib.util import find_spec
import ipaddress
import logging
import os
from pathlib import Path
import re
import signal
import socket

import httpx

MAX_WIRE = 1024 * 1024
LOOPBACK = {"127.0.0.1", "::1"}
SDK_LOG = logging.getLogger("mcp")
SDK_LOG.addHandler(logging.NullHandler())
SDK_LOG.propagate = False


def omit_session_urls(record):
    # HTTPX otherwise logs the bearer-like legacy session capability in a query string.
    return not re.search(r"[?&](?:session_id|sessionId)=",record.getMessage())


logging.getLogger("httpx").addFilter(omit_session_urls)


class ConnectionError(Exception):
    """Sanitized MCP transport failure."""


def available():
    return find_spec("mcp") is not None


def endpoint(settings, target):
    return approved_endpoint(target, settings.mcp_http_endpoints)


def approved_endpoint(target, approved):
    try:
        url = httpx.URL(target)
    except (httpx.InvalidURL, ValueError):
        raise ConnectionError("Use a valid deployment-approved endpoint.") from None
    if (len(target) > 480 or target not in approved or not url.host
            or url.userinfo or url.query or url.fragment
            or (url.scheme != "https" and (url.scheme != "http" or url.host not in LOOPBACK))):
        raise ConnectionError("Use an exact HTTPS endpoint or a literal loopback endpoint approved by deployment.")
    return url


def sse_endpoint(settings, target):
    stream = endpoint(settings,target)
    post_url = settings.mcp_sse_endpoints.get(target)
    if not post_url:
        raise ConnectionError("Approve an exact legacy SSE message endpoint in deployment.")
    messages = approved_endpoint(post_url,(post_url,))
    if ((stream.scheme,stream.host,stream.port) != (messages.scheme,messages.host,messages.port)
            or stream.path == messages.path):
        raise ConnectionError("The SSE message URL must use the stream's exact origin and a separate path.")
    return messages


def oauth_endpoint(settings, target):
    token_url = settings.mcp_oauth_endpoints.get(target)
    if not token_url:
        raise ConnectionError("Approve an exact OAuth token endpoint for this MCP server in deployment.")
    return approved_endpoint(token_url,(token_url,))


async def oauth_token(settings, server, credentials):
    url = oauth_endpoint(settings,server["target"])
    if credentials.get("token_endpoint") != str(url):
        raise ConnectionError("The saved OAuth credentials are bound to a different token endpoint.")
    data = {"grant_type":"client_credentials"}
    if credentials.get("scope"):
        data["scope"] = credentials["scope"]
    try:
        async with asyncio.timeout(server["connect_seconds"]):
            address = await pin_address(url)
            async with httpx.AsyncClient(transport=EndpointTransport(url,address,max_wire=16384),
                                         trust_env=False,follow_redirects=False) as client:
                response = await client.post(url,data=data,auth=(credentials["client_id"],credentials["client_secret"]))
    except (TimeoutError,httpx.TimeoutException):
        raise ConnectionError("The MCP OAuth token endpoint timed out.") from None
    except (httpx.HTTPError,KeyError):
        raise ConnectionError("Could not reach the approved MCP OAuth token endpoint.") from None
    if not 200 <= response.status_code < 300:
        raise ConnectionError(f"The MCP OAuth token endpoint rejected the request (HTTP {response.status_code}).")
    try:
        data = response.json()
        token = data["access_token"]
        if (data["token_type"].lower()!="bearer" or not isinstance(token,str)
                or not re.fullmatch(r"[A-Za-z0-9._~+/=-]{8,4096}",token)):
            raise ValueError()
    except (ValueError,KeyError,TypeError,AttributeError,RecursionError):
        raise ConnectionError("The MCP OAuth endpoint did not return a valid Bearer token.") from None
    return "Bearer " + token


def profile(settings, target):
    spec = settings.mcp_local_profiles.get(target)
    if (not isinstance(spec, dict) or set(spec) - {"root", "command", "args", "env"}
            or not isinstance(spec.get("root"), str) or not isinstance(spec.get("command"), str)):
        raise ConnectionError("Select a deployment-approved local profile.")
    root = Path(spec["root"])
    command = spec["command"]
    args = spec.get("args", [])
    keys = spec.get("env", [])
    if (not root.is_absolute() or root == Path("/") or not root.is_dir()
            or not re.fullmatch(r"/usr/bin/[a-zA-Z0-9_.+-]+", command) or not Path(command).is_file()
            or not isinstance(args, list) or len(args) > 20
            or any(not isinstance(item, str) or len(item) > 512 or "\x00" in item for item in args)
            or not isinstance(keys, list) or len(keys) > 12
            or any(not isinstance(item, str) or not re.fullmatch(r"[A-Z][A-Z0-9_]{0,47}", item)
                   or item in {"PATH", "HOME"} or item.startswith(("LD_", "PYTHON")) for item in keys)):
        raise ConnectionError("The approved local profile has invalid settings.")
    root = root.resolve()
    reserved = (Path("/etc"), Path("/proc"), Path("/sys"), Path("/dev"), Path("/var/run"), Path("/run"), Path("/usr"))
    if any(root.is_relative_to(path) or path.is_relative_to(root) for path in reserved) or settings.database.resolve().is_relative_to(root):
        raise ConnectionError("The local MCP profile must use a dedicated bundle outside controller and system storage.")
    return root, command, args, keys


PUBLIC_FETCH_EXCLUDED = tuple(ipaddress.ip_network(value) for value in ("64:ff9b::/96", "64:ff9b:1::/48", "2002::/16", "2001::/32"))


async def pin_address(url, *, allow_loopback=True):
    if url.host in LOOPBACK:
        if not allow_loopback:
            raise ConnectionError("The endpoint is outside the public network policy.")
        return url.host
    try:
        records = await asyncio.get_running_loop().getaddrinfo(url.host, url.port or 443, type=socket.SOCK_STREAM)
        addresses = list(dict.fromkeys(ipaddress.ip_address(record[4][0]) for record in records))
    except (OSError, ValueError):
        raise ConnectionError("Endpoint DNS lookup failed.") from None
    if not addresses or any(not item.is_global or item.is_multicast or item.is_reserved
                            or (item.version == 6 and item.ipv4_mapped)
                            or (not allow_loopback and item.version == 6 and
                                any(item in network for network in PUBLIC_FETCH_EXCLUDED)) for item in addresses):
        raise ConnectionError("The endpoint resolves to an address outside the public network policy.")
    return str(addresses[0])


class LimitedStream(httpx.AsyncByteStream):
    def __init__(self, body, transport):
        self.body = body
        self.transport = transport

    async def __aiter__(self):
        async for part in self.body:
            self.transport.received += len(part)
            if self.transport.received > self.transport.max_wire:
                raise ConnectionError("Response exceeded the connection size limit.")
            yield part

    async def aclose(self):
        await self.body.aclose()


class EndpointTransport(httpx.AsyncBaseTransport):
    def __init__(self, url, address, *, max_wire=MAX_WIRE, allow_redirect_responses=False):
        self.url = url
        self.address = address
        self.received = 0
        self.max_wire = max_wire
        self.allow_redirect_responses = allow_redirect_responses
        self.transport = httpx.AsyncHTTPTransport(trust_env=False, retries=0, limits=httpx.Limits(max_connections=2))

    def allowed(self, request):
        return request.url == self.url

    async def handle_async_request(self, request):
        if not self.allowed(request):
            raise ConnectionError("The request attempted to change the approved endpoint.")
        headers = request.headers.copy()
        headers["Accept-Encoding"] = "identity"
        target = request.url.copy_with(host=self.address)
        reply = await self.transport.handle_async_request(httpx.Request(
            request.method, target, stream=request.stream, headers=headers,
            extensions={**request.extensions, "sni_hostname": self.url.host},
        ))
        if ((300 <= reply.status_code < 400 and not self.allow_redirect_responses)
                or reply.headers.get("content-encoding", "identity") != "identity"):
            await reply.aclose()
            raise ConnectionError("HTTP redirects and compressed responses are disabled.")
        reply.stream = LimitedStream(reply.stream, self)
        return reply

    async def aclose(self):
        await self.transport.aclose()


class LegacyEndpointTransport(EndpointTransport):
    def __init__(self, url, messages, address):
        super().__init__(url,address)
        self.messages = messages
        self.session_query = None
        self.blocked = False

    def allowed(self, request):
        authorized = request.method == "GET" and request.url == self.url
        if (request.method == "POST" and request.url.copy_with(query=None)==self.messages
                and re.fullmatch(rb"(?:session_id|sessionId)=[A-Za-z0-9_-]{1,128}",request.url.query)):
            if self.session_query is None:
                self.session_query = request.url.query
            authorized = request.url.query == self.session_query
        self.blocked |= not authorized
        return authorized


def network_filter(*, allow=None):
    """Export a seccomp filter for the isolated single-process server."""
    handle = os.memfd_create("atlas-mcp-filter")
    try:
        lib = ctypes.CDLL("libseccomp.so.2")
        lib.seccomp_init.argtypes = [ctypes.c_uint32]
        lib.seccomp_init.restype = ctypes.c_void_p
        lib.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
        lib.seccomp_rule_add.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.c_uint]
        lib.seccomp_export_bpf.argtypes = [ctypes.c_void_p, ctypes.c_int]
        lib.seccomp_release.argtypes = [ctypes.c_void_p]
        permit = 0x7fff0000
        reject = 0x00050000 | errno.EPERM
        context = lib.seccomp_init(permit if allow is None else reject)
        if not context:
            raise OSError()
        try:
            rules = allow if allow is not None else (
                b"clone",b"clone3",b"fork",b"vfork",b"socket",b"socketpair",
                b"unshare",b"setns",b"mount",b"ptrace",b"io_uring_setup",
            )
            rule_action = permit if allow is not None else reject
            for syscall in rules:
                number = lib.seccomp_syscall_resolve_name(syscall)
                if number >= 0 and lib.seccomp_rule_add(context, rule_action, number, 0):
                    raise OSError()
            if lib.seccomp_export_bpf(context, handle):
                raise OSError()
        finally:
            lib.seccomp_release(context)
        os.lseek(handle, 0, os.SEEK_SET)
        return handle
    except BaseException:
        os.close(handle)
        raise


@asynccontextmanager
async def stdio(spec, credentials):
    import anyio
    from mcp.shared.message import SessionMessage
    from mcp.types import JSONRPCMessage

    root, command, args, keys = spec
    if not Path("/usr/bin/bwrap").is_file() or not Path("/usr/bin/prlimit").is_file():
        raise ConnectionError("The local MCP sandbox is unavailable.")
    try:
        seccomp = network_filter()
    except (AttributeError, OSError):
        raise ConnectionError("The local MCP sandbox could not load its security policy.") from None
    try:
        config = os.memfd_create("atlas-mcp-config")
        try:
            environment = [part for key in keys if key in credentials for part in ("--setenv", key, credentials[key])]
            os.write(config, ("\x00".join(environment) + ("\x00" if environment else "")).encode())
            os.lseek(config, 0, os.SEEK_SET)
            process = await asyncio.create_subprocess_exec(
                "/usr/bin/prlimit", "--as=268435456", "--cpu=15", "--nofile=64", "--core=0", "--fsize=8388608", "--",
                "/usr/bin/bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--cap-drop", "ALL",
                "--ro-bind", "/usr/bin", "/usr/bin", "--ro-bind", "/usr/lib", "/usr/lib",
                "--ro-bind-try", "/usr/lib64", "/usr/lib64", "--symlink", "usr/bin", "/bin",
                "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
                "--ro-bind", str(root), "/tool", "--dev", "/dev", "--size", "8388608", "--tmpfs", "/tmp",
                "--chdir", "/tool", "--clearenv", "--setenv", "HOME", "/tmp", "--setenv", "PATH", "/usr/bin",
                "--args", str(config), "--seccomp", str(seccomp), "--", command, *args,
                env={"PATH": "/usr/bin", "LANG": "C.UTF-8"}, pass_fds=(config, seccomp), start_new_session=True,
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
                limit=MAX_WIRE,
            )
        finally:
            os.close(config)
    finally:
        os.close(seccomp)

    inbound, read = anyio.create_memory_object_stream(0)
    write, outbound = anyio.create_memory_object_stream(0)

    async def receive():
        seen = 0
        async with inbound:
            while line := await process.stdout.readline():
                seen += len(line)
                if seen > MAX_WIRE:
                    raise ConnectionError("MCP output exceeded the connection size limit.")
                await inbound.send(SessionMessage(JSONRPCMessage.model_validate_json(line)))

    async def send():
        async with outbound:
            async for message in outbound:
                process.stdin.write(message.message.model_dump_json(by_alias=True, exclude_none=True).encode() + b"\n")
                await process.stdin.drain()

    try:
        async with anyio.create_task_group() as nursery, read, write:
            nursery.start_soon(receive)
            nursery.start_soon(send)
            try:
                yield read, write
            finally:
                nursery.cancel_scope.cancel()
    finally:
        if process.returncode is None:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        process.stdin.close()
        await process.wait()


@asynccontextmanager
async def session(settings, server, credentials):
    if not available():
        raise ConnectionError("Install the optional MCP requirements to connect.")
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    if server["transport"] == "stdio":
        transport = stdio(profile(settings, server["target"]), credentials)
        async with transport as streams, ClientSession(*streams, read_timeout_seconds=timedelta(seconds=server["execution_seconds"])) as client:
            async with asyncio.timeout(server["connect_seconds"]):
                capabilities = await client.initialize()
            yield client, capabilities
        return
    url = endpoint(settings, server["target"])
    async with asyncio.timeout(server["connect_seconds"]):
        address = await pin_address(url)
    if server["sse_post"]:
        from mcp.client.sse import sse_client

        messages = sse_endpoint(settings,server["target"])
        if str(messages) != server["sse_post"]:
            raise ConnectionError("The approved SSE message URL changed. Update and review the server configuration.")

        pinned = LegacyEndpointTransport(url,messages,address)

        def client_factory(**kwargs):
            return httpx.AsyncClient(transport=pinned,trust_env=False,follow_redirects=False,**kwargs)

        try:
            async with sse_client(str(url),headers=credentials,timeout=server["connect_seconds"],
                                  sse_read_timeout=server["connect_seconds"]+server["execution_seconds"],
                                  httpx_client_factory=client_factory) as streams:
                async with ClientSession(*streams,read_timeout_seconds=timedelta(seconds=server["execution_seconds"])) as client:
                    async with asyncio.timeout(server["connect_seconds"]):
                        capabilities = await client.initialize()
                    yield client,capabilities
        except Exception:
            if pinned.blocked:
                raise ConnectionError("The legacy SSE server advertised an unapproved message URL.") from None
            raise
        return
    httpx_transport = EndpointTransport(url, address)
    async with httpx.AsyncClient(transport=httpx_transport, trust_env=False, follow_redirects=False,
                                 headers=credentials, timeout=server["connect_seconds"]) as http:
        async with streamable_http_client(str(url), http_client=http) as (read, write, _):
            async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=server["execution_seconds"])) as client:
                async with asyncio.timeout(server["connect_seconds"]):
                    capabilities = await client.initialize()
                yield client, capabilities
