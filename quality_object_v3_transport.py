"""Fixed TLS Object-only transport. Called solely after v3 admission/reservation.
No SDK, redirects, retry, fallback, ambient credential or model selection.
"""
import re,time,socket,ssl
from advisor_diagnostics import AdvisorFailure
from advisor_quota import quota_metadata
from advisor_provider import strict_json
from advisor_groq import framed_complete,HOST,PATH
from wordpress_secure_https import create_verified_connection,parse_http_response

def exchange(body,key,timeout):
    """Credentials go only to a fixed verified public host; no redirects/retries."""
    if type(body) is not bytes or len(body)>32768 or not 1<=timeout<=60:raise ValueError('Bounded cloud request required')
    if type(key) is not str or not re.fullmatch(r'gsk_[A-Za-z0-9_-]{16,200}',key):raise ValueError('Explicit Groq key required')
    payload=strict_json(body.decode('utf-8'))
    if (type(payload) is not dict or set(payload)!={'model','messages','response_format','stream','temperature','reasoning_effort','include_reasoning','max_completion_tokens'}
            or payload.get('model')!='openai/gpt-oss-120b' or payload.get('response_format')!={'type':'json_object'}
            or payload.get('stream') is not False or payload.get('include_reasoning') is not False
            or payload.get('reasoning_effort')!='high' or type(payload.get('max_completion_tokens')) is not int
            or payload['max_completion_tokens']!=4096 or type(payload.get('temperature')) is not int or payload['temperature']!=0):
        raise ValueError('Only exact v3 Object transport permitted')
    deadline=time.monotonic()+timeout;connection=None;stage='connect';status_hint=None
    try:
        connection=create_verified_connection(HOST,timeout=timeout)
        def remaining():
            duration=deadline-time.monotonic()
            if duration<=0:raise TimeoutError()
            connection.settimeout(duration)
        remaining();stage='send'
        head=('POST '+PATH+' HTTP/1.1\r\nHost: '+HOST+'\r\nAuthorization: Bearer '+key+
            '\r\nContent-Type: application/json\r\nAccept: application/json\r\nAccept-Encoding: identity\r\nConnection: close\r\nContent-Length: '+str(len(body))+'\r\n\r\n')
        connection.sendall(head.encode('ascii')+body)
        raw=bytearray();stage='read'
        while True:
            remaining();chunk=connection.recv(min(4096,98305-len(raw)))
            if not chunk:break
            raw.extend(chunk)
            if len(raw)>98304:raise ValueError()
            hint=re.match(rb'HTTP/1\.[01] ([2-5][0-9]{2}) ',raw)
            if hint:status_hint=int(hint[1])
            if framed_complete(raw):break
            if b'\r\n\r\n' not in raw and len(raw)>16384:raise ValueError()
        stage='http';response=parse_http_response(bytes(raw))
        if response.status!=200:
            error={}
            try:
                envelope=strict_json(response.body.decode('utf-8'))
                if type(envelope) is dict and type(envelope.get('error')) is dict:error=envelope['error']
            except Exception:pass
            from advisor_diagnostics import contract_failure_diagnostic
            diagnostic=contract_failure_diagnostic(body,error) if error.get('code')=='json_validate_failed' else None
            raise AdvisorFailure('http_error','http',http_status=response.status,provider_code=error.get('code'),provider_type=error.get('type'),quota=quota_metadata(response.headers,error,now=time.time()),contract_diagnostic=diagnostic)
        types=[v.lower().split(';')[0].strip() for k,v in response.headers if k=='content-type']
        if types!=['application/json'] or len(response.body)>65536:raise ValueError()
        stage='json';payload=strict_json(response.body.decode('utf-8'))
        return response.body  # Exact received JSON bytes, not a reserialized envelope.
    except AdvisorFailure:raise
    except (TimeoutError,socket.timeout):raise AdvisorFailure('timeout',stage) from None
    except ssl.SSLError:raise AdvisorFailure('tls_failed',stage) from None
    except OSError:raise AdvisorFailure('network_failed',stage) from None
    except Exception:raise AdvisorFailure('invalid_json' if stage=='json' else 'invalid_http',stage,http_status=status_hint) from None
    finally:
        key=None
        if connection is not None:connection.close()
