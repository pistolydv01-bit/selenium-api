import socket,ipaddress
from urllib.parse import urlsplit

def public_https(url):
    try:
        p=urlsplit(url)
        if p.scheme!='https' or not p.hostname or p.username or p.password or p.port not in (None,443): return False
        if '\\' in url or any(ord(c)<33 for c in url): return False
        addresses=socket.getaddrinfo(p.hostname,443,type=socket.SOCK_STREAM)
        return bool(addresses) and all(ipaddress.ip_address(a[4][0]).is_global for a in addresses)
    except (ValueError,OSError,TypeError): return False
