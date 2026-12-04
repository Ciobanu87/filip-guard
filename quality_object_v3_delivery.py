"""Private operator last hop. A runner cache is never delivery or ACK authority.

Receiver runs in the owner's private endpoint, not Actions. Authentication is the
existing native owner conversation/SSH session; a digest is not identity. The
separate ACK run still requires the exact protected GitHub owner review.
"""
from hashlib import sha256
import os
from pathlib import Path
import stat
import tempfile
from advisor_provider import strict_json
from advisor_groq_object_profile import canonical


def private_endpoint():
    if os.environ.get('GITHUB_ACTIONS')=='true':
        raise ValueError('Hosted runner cannot certify private operator custody')


def read_private(path):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as f:
        info=os.fstat(f.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode & 0o077
                or info.st_nlink!=1 or info.st_size>65536):raise ValueError('Private exact receipt required')
        return f.read(65537)


def receive(stream,context,baseline,*,directory,expected_receipt_sha256=None):
    """Complete bounded authenticated transfer, validate, then publish durably.

    No ACK, inference, key, API client or automatic recovery. An interrupted or
    changed transfer cannot become a recipient receipt. Returned bytes are the
    exact canonical receipt, not a resaved pretty wrapper or a filename claim.
    """
    private_endpoint()
    from operations_quality_object_v3 import validate_returned_receipt
    chunks=[];size=0
    while True:
        chunk=stream.read(min(4096,131073-size))
        if type(chunk) is not bytes:raise ValueError('Exact private transfer bytes required')
        if not chunk:break
        size+=len(chunk)
        if size>131072:raise ValueError('Bounded complete private transfer required')
        chunks.append(chunk)
    wire=b''.join(chunks)
    report=strict_json(wire.decode('utf-8'));receipt=validate_returned_receipt(context,report,baseline)
    raw=canonical(receipt).encode();digest=sha256(raw).hexdigest()
    if expected_receipt_sha256 is not None and digest!=expected_receipt_sha256:raise ValueError('Transfer receipt differs')
    directory=Path(directory);info=directory.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode & 0o077:
        raise ValueError('Private operator directory required')
    path=directory/(digest+'.receipt.json')
    fd,name=tempfile.mkstemp(prefix='.receipt-incomplete-',dir=directory)
    try:
        with os.fdopen(fd,'wb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
        try:os.link(name,path,follow_symlinks=False)
        except FileExistsError:
            if read_private(path)!=raw:raise ValueError('Existing private destination differs')
    finally:os.unlink(name)
    fd=os.open(directory,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:os.fsync(fd)
    finally:os.close(fd)
    if read_private(path)!=raw:raise ValueError('Private readback differs; no ACK')
    return path


def confirmation(context,report,baseline,path,*,authenticated_message_sha256):
    """Prepare intent ONLY after native owner-message identity/confirmation review.

    Caller must authenticate the real owner message in the original private
    relay; this helper does not turn a boolean, local save or random hash into
    identity. Independent owner approval of the separate ACK grant/run is also
    enforced by GitHub before secrets. Nothing here dispatches an ACK.
    """
    import re
    private_endpoint()
    from operations_quality_object_v3 import validate_returned_receipt
    receipt=validate_returned_receipt(context,report,baseline);raw=canonical(receipt).encode()
    if read_private(path)!=raw:raise ValueError('Operator bytes differ')
    if type(authenticated_message_sha256) is not str or not re.fullmatch('[a-f0-9]{64}',authenticated_message_sha256):
        raise ValueError('Authenticated private owner confirmation required')
    digest=sha256(raw).hexdigest()
    return {'schema':'v3-owner-private-delivery-v1','channel':'original-authenticated-owner-relay','operator':'Ciobanu87',
        'receipt_sha256':digest,'received_bytes_sha256':digest,'response_sha256':receipt['response_sha256'],
        'confirmation_sha256':authenticated_message_sha256}
