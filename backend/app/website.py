import ipaddress
import socket
import ssl
from datetime import datetime, timezone
from urllib.parse import urlparse

import httpx


def validate_url(url):
    parsed=urlparse(url)
    if parsed.scheme not in ('http','https') or not parsed.hostname:
        raise ValueError('Use an explicit http:// or https:// website URL')
    host=parsed.hostname.lower().rstrip('.')
    if host in ('localhost','localhost.localdomain') or host.endswith('.local'):
        raise ValueError('Private and local hosts are not allowed')
    for answer in socket.getaddrinfo(host,None):
        address=answer[4][0]
        ip=ipaddress.ip_address(address)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise ValueError('Private-network destinations are not allowed')
    if parsed.port and not 0 < parsed.port < 65536:
        raise ValueError('Invalid destination port')
    return parsed


def assess(url,authorized):
    if not authorized:
        raise ValueError('Domain authorization is required')
    parsed=validate_url(url)
    findings=[]
    if parsed.scheme!='https':
        findings.append({'check':'HTTPS','status':'fail','detail':'The submitted URL does not require HTTPS.'})
    else:
        findings.append({'check':'HTTPS','status':'pass','detail':'The URL uses HTTPS.'})

    with httpx.Client(timeout=10,follow_redirects=False,max_redirects=0) as client:
        response=client.get(url,headers={'User-Agent':'SentinelForge-X-Passive/1.0'})
    headers={k.lower():v for k,v in response.headers.items()}
    required={
        'strict-transport-security':'HSTS',
        'content-security-policy':'Content-Security-Policy',
        'x-content-type-options':'X-Content-Type-Options',
        'referrer-policy':'Referrer-Policy',
        'permissions-policy':'Permissions-Policy',
    }
    for header,label in required.items():
        status='pass' if header in headers else 'fail'
        findings.append({'check':label,'status':status,'detail':headers.get(header,'Header not observed.')})

    set_cookies=response.headers.get_list('set-cookie') if hasattr(response.headers,'get_list') else []
    cookie_state=[]
    for cookie in set_cookies:
        lower=cookie.lower()
        cookie_state.append({
            'secure':'secure' in lower,
            'httponly':'httponly' in lower,
            'samesite':('samesite=none' if 'samesite=none' in lower else 'samesite=lax' if 'samesite=lax' in lower else 'samesite=strict' if 'samesite=strict' in lower else 'missing'),
            'observed':cookie[:160],
        })
    mixed=False
    if parsed.scheme=='https':
        try:
            body=response.text
            mixed='http://' in body.lower()
        except Exception:
            mixed=False
    findings.append({'check':'Mixed content','status':'fail' if mixed else 'pass','detail':'HTTP resource references observed.' if mixed else 'No obvious HTTP references found in the response body.'})

    certificate=None
    if parsed.scheme=='https':
        ctx=ssl.create_default_context()
        try:
            with socket.create_connection((parsed.hostname,parsed.port or 443),timeout=10) as sock:
                with ctx.wrap_socket(sock,server_hostname=parsed.hostname) as tls:
                    cert=tls.getpeercert()
                    expiry=ssl.cert_time_to_seconds(cert['notAfter'])
                    certificate={'subject':cert.get('subject'),'expires_at':datetime.fromtimestamp(expiry,timezone.utc).isoformat(),'valid':expiry>datetime.now(timezone.utc).timestamp()}
        except (socket.timeout,ssl.SSLError,OSError):
            certificate={'subject':None,'expires_at':None,'valid':False}

    return {
        'url':url,
        'status_code':response.status_code,
        'headers':headers,
        'cookies':cookie_state,
        'certificate':certificate,
        'findings':findings,
        'limitations':'Passive response inspection only; DNS and redirect behavior may vary, and this is not a penetration test.',
    }
