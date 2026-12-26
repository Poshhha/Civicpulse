"""Phase 3 privacy utilities: EXIF stripping, hashed tracking tokens, masking, and rate limiting."""
from collections import defaultdict, deque
from hashlib import sha256
from hmac import compare_digest
from io import BytesIO
from threading import Lock
import secrets
import time

from PIL import Image, ImageOps

PROTECTED_MODES = frozenset({'identity_protected', 'anonymous'})
FORMAT_BY_EXT = {'.jpg': 'JPEG', '.jpeg': 'JPEG', '.png': 'PNG', '.webp': 'WEBP'}


def sanitize_image_bytes(image_content: bytes, extension: str) -> bytes:
    """Re-encode an uploaded image without EXIF, GPS, XMP, or embedded metadata."""
    ext = extension.lower()
    fmt = FORMAT_BY_EXT.get(ext)
    if fmt is None:
        raise ValueError(f'Unsupported image extension: {extension}')

    with Image.open(BytesIO(image_content)) as img:
        img = ImageOps.exif_transpose(img)
        if fmt == 'JPEG':
            if img.mode not in ('RGB', 'L'):
                img = img.convert('RGB')
            clean = Image.new(img.mode, img.size)
            clean.putdata(list(img.getdata()))
            out = BytesIO()
            clean.save(out, format='JPEG', quality=88, optimize=True)
            return out.getvalue()
        if fmt == 'PNG':
            mode = img.mode if img.mode in ('RGB', 'RGBA', 'L', 'LA') else 'RGBA'
            if img.mode != mode:
                img = img.convert(mode)
            clean = Image.new(img.mode, img.size)
            clean.putdata(list(img.getdata()))
            out = BytesIO()
            clean.save(out, format='PNG', optimize=True)
            return out.getvalue()
        # WEBP
        mode = img.mode if img.mode in ('RGB', 'RGBA') else 'RGBA'
        if img.mode != mode:
            img = img.convert(mode)
        clean = Image.new(img.mode, img.size)
        clean.putdata(list(img.getdata()))
        out = BytesIO()
        clean.save(out, format='WEBP', quality=86, method=4)
        return out.getvalue()


def generate_tracking_token() -> tuple[str, str]:
    """Return (plaintext_token, sha256_hex_hash). Only store the hash."""
    token = secrets.token_urlsafe(32)
    return token, hash_tracking_token(token)


def hash_tracking_token(token: str) -> str:
    """Compute a deterministic SHA-256 hex digest for a guest tracking token."""
    return sha256(token.strip().encode('utf-8')).hexdigest()


def verify_tracking_token(token: str, expected_hash: str) -> bool:
    """Constant-time verification of a tracking token against its stored hash."""
    if not token or not expected_hash:
        return False
    return compare_digest(hash_tracking_token(token), expected_hash)


def is_identity_protected(complaint: dict) -> bool:
    """Return True when the reporter's identity must be hidden from officers/referrals."""
    mode = (complaint.get('reporting_mode') or 'normal').strip().lower()
    return mode in PROTECTED_MODES or bool(complaint.get('is_anonymous')) or complaint.get('user_id') is None


def mask_complaint_for_role(complaint: dict, role: str) -> dict:
    """Strip sensitive internal/identity fields before returning a complaint payload."""
    result = dict(complaint)
    # Never expose tracking token hashes to any caller.
    result.pop('tracking_token_hash', None)
    if role == 'officer' and is_identity_protected(result):
        result.pop('user_id', None)
        result['reporter_identity_hidden'] = True
    elif role == 'officer':
        result['reporter_identity_hidden'] = False
    return result


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter keyed by hashed client identifier."""

    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def _key(self, bucket: str, client_id: str) -> str:
        digest = sha256(f'{bucket}:{client_id}'.encode('utf-8')).hexdigest()[:24]
        return f'{bucket}:{digest}'

    def allow(self, bucket: str, client_id: str, *, limit: int, window_seconds: int) -> bool:
        now = time.monotonic()
        cutoff = now - window_seconds
        key = self._key(bucket, client_id or 'unknown')
        with self._lock:
            q = self._buckets[key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= limit:
                return False
            q.append(now)
            return True

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


rate_limiter = SlidingWindowRateLimiter()
