"""仅在 private Verifier 内记录诊断;记录失败不得改变评分或异常."""
from functools import wraps
import hashlib
import json
import os
from pathlib import Path
import stat
import sys

_RECORDS = []
_LIMIT = 64 * 1024 * 1024


def _plain(value, depth=0):
    if depth > 8:
        return repr(value)[:2000]
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        return value[:4000]
    if isinstance(value, dict):
        return {str(k): _plain(v, depth + 1) for k, v in list(value.items())[:100]}
    if isinstance(value, (list, tuple, set)):
        items = sorted(value, key=repr) if isinstance(value, set) else value
        return [_plain(v, depth + 1) for v in list(items)[:100]]
    return repr(value)[:4000]


def _record(**entry):
    try:
        _RECORDS.append(_plain(entry))
        del _RECORDS[:-100]
        directory = Path(os.environ.get("EFFBENCH_VERIFIER_LOG_DIR", "/logs/verifier"))
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "checks.json").write_text(
            json.dumps({"schema_version": 1, "checks": _RECORDS[-100:]}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    except Exception as exc:
        try:
            print(f"Verifier diagnostics unavailable: {type(exc).__name__}", file=sys.stderr)
        except Exception:
            pass


def _file(value):
    if not isinstance(value, (str, Path)):
        return _plain(value)
    path = Path(value)
    result = {"path": str(path)}
    try:
        metadata = path.lstat()
    except FileNotFoundError:
        result["exists"] = False
        return result
    if not stat.S_ISREG(metadata.st_mode):
        result["rejected"] = "symlink" if stat.S_ISLNK(metadata.st_mode) else "non_regular"
        return result
    result["bytes"] = metadata.st_size
    if result["bytes"] > _LIMIT:
        result["hash_skipped"] = "over_64_MiB"
        return result
    digest = hashlib.sha256()
    # O_NONBLOCK/O_NOFOLLOW 防止 stat 后路径被换成 FIFO 或 symlink.
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        opened = os.fstat(stream.fileno())
        if not stat.S_ISREG(opened.st_mode):
            result["rejected"] = "non_regular"
            return result
        total = 0
        while total <= _LIMIT:
            block = stream.read(min(1024 * 1024, _LIMIT + 1 - total))
            if not block:
                break
            total += len(block)
            digest.update(block)
        after = os.fstat(stream.fileno())
    if total > _LIMIT:
        result.update(hash_skipped="read_limit_exceeded", truncated=True, read_bytes=total)
        return result
    if total != opened.st_size or (opened.st_size, opened.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        result.update(hash_skipped="changed_during_hash", read_bytes=total)
        return result
    result["sha256"] = digest.hexdigest()
    return result


def _difference(actual, expected, path="$"):
    if type(actual) is not type(expected):
        return {"property": path, "actual": actual, "expected": expected}
    if isinstance(actual, dict):
        for key in sorted(actual.keys() | expected.keys(), key=repr):
            if key not in actual or key not in expected:
                return {"property": f"{path}[{key!r}]", "actual": actual.get(key, "<missing>"),
                        "expected": expected.get(key, "<missing>")}
            result = _difference(actual[key], expected[key], f"{path}[{key!r}]")
            if result:
                return result
    elif isinstance(actual, (list, tuple)):
        if len(actual) != len(expected):
            return {"property": path + ".length", "actual": len(actual), "expected": len(expected)}
        for index, (left, right) in enumerate(zip(actual, expected)):
            result = _difference(left, right, f"{path}[{index}]")
            if result:
                return result
    elif actual != expected:
        return {"property": path, "actual": actual, "expected": expected}
    return None


def _text(value):
    path = Path(value)
    metadata = path.lstat()
    if not stat.S_ISREG(metadata.st_mode) or metadata.st_size > _LIMIT:
        return None
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            return None
        data = stream.read(_LIMIT + 1)
    return data.decode() if len(data) <= _LIMIT else None


def comparison(name, actual, expected, passed):
    """记录原比较结果及首个结构差异;不计算或修改原 metric."""
    try:
        _record(kind="comparison", name=name, passed=bool(passed),
                first_difference=None if passed else _difference(actual, expected),
                actual=actual, expected=expected)
    except Exception:
        pass


def inputs(name, actual=None, expected=None):
    """在执行 metric 前记录文件 hashes;缺失或不可读输入不得改变原异常."""
    try:
        _record(kind="inputs", name=name, actual=_file(actual), expected=_file(expected))
    except Exception as exc:
        _record(kind="inputs", name=name, diagnostic_error=type(exc).__name__)


def failure(property, actual, expected, **context):
    """记录原失败分支并返回 0;lazy values 的错误不得掩盖原评分."""
    try:
        actual = actual() if callable(actual) else actual
        expected = expected() if callable(expected) else expected
        location = context.pop("location", {})
        if "slide_idx" in location:
            context["slide"] = location["slide_idx"]
        if "shape1" in location:
            context["shape_id"] = getattr(location["shape1"], "shape_id", None)
        if property.startswith("table."):
            context.update({k: location[k] for k in ("row_idx", "col_idx") if k in location})
        _record(kind="comparison", passed=False,
                first_difference={"property": property, "actual": actual, "expected": expected},
                context=context)
    except Exception as exc:
        _record(kind="comparison", passed=False, property=property,
                diagnostic_error=type(exc).__name__)
    return 0


def exception(name, exc):
    """记录异常类型与原因,由 caller 保持原异常传播或评分策略."""
    try:
        _record(kind="exception", name=name, exception_type=type(exc).__name__, message=str(exc))
    except Exception:
        pass


def observed(function):
    """装饰原 metric,保存输入文件 hashes 和结果,原返回值和异常保持不变."""
    @wraps(function)
    def wrapped(*args, **kwargs):
        inputs(function.__name__, args[0] if args else None, args[1] if len(args) > 1 else None)
        try:
            result = function(*args, **kwargs)
        except Exception as exc:
            exception(function.__name__, exc)
            raise
        _record(kind="result", name=function.__name__, score=result)
        return result
    return wrapped


def metric(name, score, actual, expected):
    """记录 multi-metric 的原分数和输入;文本/JSON 失败额外给首处差异."""
    try:
        detail = None
        if score < 1 and name == "diff_text_file" and actual and expected:
            left, right = _text(actual), _text(expected)
            if left is not None and right is not None:
                detail = _difference(left.splitlines(), right.splitlines())
        elif score < 1 and name == "check_json" and actual and isinstance(expected, dict):
            document = json.loads(_text(actual))
            for rule in expected.get("expect", []):
                value = document
                for key in rule["key"]:
                    value = value.get(key) if isinstance(value, dict) else None
                if rule.get("method") == "eq" and value != rule["ref"]:
                    detail = {"property": ".".join(rule["key"]), "actual": value, "expected": rule["ref"]}
                    break
        _record(kind="metric", name=name, score=score, actual=_file(actual),
                expected=_file(expected), first_difference=detail)
    except Exception as exc:
        _record(kind="metric", name=name, score=score, diagnostic_error=type(exc).__name__)


def preserve(callback):
    """尽力保存 Verifier 产物,保存错误只进入 stderr/checks,不覆盖原评分."""
    try:
        callback()
    except Exception as exc:
        exception("persist_artifacts", exc)
