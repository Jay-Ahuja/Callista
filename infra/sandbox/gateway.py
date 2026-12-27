"""Only this process joins both networks. No API tokens or host mounts."""
import asyncio
import ipaddress
import socket

ALLOWED = {
    "api.anthropic.com", "platform.claude.com", "claude.ai",
    "console.anthropic.com", "auth.openai.com", "api.openai.com",
    "chatgpt.com", "registry.npmjs.org",
}


async def destination(authority):
    name, sep, port = authority.partition(":")
    if not sep or port != "443" or name not in ALLOWED:
        raise ValueError("denied")
    records = await asyncio.get_running_loop().getaddrinfo(
        name, 443, family=socket.AF_INET, type=socket.SOCK_STREAM)
    ip = ipaddress.ip_address(records[0][4][0])
    if not ip.is_global or ip.is_multicast or ip.is_reserved:
        raise ValueError("non-public address")
    return str(ip), 443


async def copy(reader, writer):
    while data := await reader.read(65536):
        writer.write(data)
        await writer.drain()
    writer.write_eof()


async def relay(reader, writer, target=None):
    peer = None
    try:
        if target is None:
            header = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 8)
            method, authority, version = header.split(b"\r\n")[0].decode("ascii").split()
            if method != "CONNECT" or version not in ("HTTP/1.0", "HTTP/1.1"):
                raise ValueError("CONNECT only")
            address = await destination(authority)
        else:
            address = target
        upstream, peer = await asyncio.wait_for(asyncio.open_connection(*address), 10)
        if target is None:
            writer.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
        await asyncio.gather(copy(reader, peer), copy(upstream, writer))
    except (ValueError, OSError, asyncio.IncompleteReadError, asyncio.LimitOverrunError,
            asyncio.TimeoutError):
        if peer is None:
            writer.write(b"HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n")
    finally:
        writer.close()
        if peer:
            peer.close()


async def main():
    # Only listen for CONNECT on the private interface.
    private = socket.gethostbyname("task-gateway")
    servers = [await asyncio.start_server(relay, private, 3128)]
    for port in (3000, 3773):
        servers.append(await asyncio.start_server(
            lambda r, w, p=port: relay(r, w, ("task-worker", p)), "0.0.0.0", port))
    await asyncio.gather(*(s.serve_forever() for s in servers))


if __name__ == "__main__":
    asyncio.run(main())
