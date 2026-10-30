"""Local provider keys: environment first, private user file second. Never print values."""
from __future__ import annotations
import argparse
import getpass
import json
import os
from pathlib import Path
import re
import shlex
import stat
import tempfile

NAMES = {"scrapecreators": ("RECON_SCRAPECREATORS_API_KEY", "SCRAPECREATORS_API_KEY"), "tikhub": ("RECON_TIKHUB_API_KEY", "TIKHUB_API_KEY", "TIKHUB_TOKEN")}

def credentials_path():
    return Path(os.environ.get("RECON_CREDENTIALS_FILE", str(Path.home()/".config/konkurent/credentials.env"))).expanduser()

def provider_paths(service):
    common=credentials_path()
    if "RECON_CREDENTIALS_FILE" in os.environ or service != "tikhub": return [common]
    return [common.parent/"tikhub.env", common]

def locate_key(service):
    if service not in NAMES: raise ValueError("Unknown provider")
    for name in NAMES[service]:
        value=os.environ.get(name, "").strip()
        if value: return value, "environment", name
    for path in provider_paths(service):
        values=read_private(path)
        for name in NAMES[service]:
            if values.get(name, "").strip(): return values[name].strip(), str(path), name
    return None, str(provider_paths(service)[0]), NAMES[service][0]

def read_private(path):
    path=Path(path)
    if not path.exists(): return {}
    if path.is_symlink() or not path.is_file(): raise ValueError("Credential file must be a regular local file")
    info=path.stat()
    if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
        raise ValueError("Credential file must belong to this user with permissions 600")
    result={}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#"): continue
        match=re.fullmatch(r"\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*",line)
        if not match: raise ValueError("Invalid credential file line; shell execution is unavailable")
        key, raw=match.groups()
        # Parse quoting/comments without shell evaluation or variable/command interpolation.
        value=shlex.split(raw,comments=True,posix=True)
        if len(value)>1: raise ValueError("Credential value must be one quoted or unquoted token")
        if key in result: raise ValueError("Duplicate credential variable")
        result[key]=value[0] if value else ""
    return result

def get_key(service):
    value, _, _ = locate_key(service)
    if not value: raise ValueError("Provider key missing; configure it locally with credentials.py set")
    return value

def key_status(service):
    value, source, variable = locate_key(service)
    return {"service":service,"configured":bool(value),"source":source,"variable":variable}

def set_key(service, value):
    if service not in NAMES or not value.strip() or any(c.isspace() for c in value):
        raise ValueError("A nonempty token without whitespace is required")
    path=provider_paths(service)[0]
    path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    if path.parent.is_symlink(): raise ValueError("Credential directory must not be a symlink")
    path.parent.chmod(0o700)
    previous=read_private(path)
    for alias in NAMES[service]:previous.pop(alias,None)
    previous[NAMES[service][0]]=value.strip()
    # Tokens are literal strings, never evaluated as shell commands.
    lines=["# Private provider credentials. Never commit or paste these values into chat."]
    lines += [name+"="+shlex.quote(secret) for name,secret in sorted(previous.items())]
    fd,temporary=tempfile.mkstemp(prefix=".credentials-",dir=path.parent)
    try:
        os.fchmod(fd,0o600)
        with os.fdopen(fd,"w",encoding="utf-8") as stream:stream.write("\n".join(lines)+"\n")
        Path(temporary).replace(path)
    finally:
        Path(temporary).unlink(missing_ok=True)
    return {"service":service,"configured":True,"file":str(path),"permissions":"600","secret_printed":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    sub.add_parser("status")
    p=sub.add_parser("set");p.add_argument("--service",choices=list(NAMES),required=True)
    args=parser.parse_args()
    try:
        if args.command=="status": result={"providers":[key_status(name) for name in NAMES],"network_called":False}
        else:
            if not __import__("sys").stdin.isatty(): raise ValueError("Enter the key in your own interactive terminal")
            result=set_key(args.service,getpass.getpass("API key (hidden; not logged): "))
        print(json.dumps(result,ensure_ascii=False,indent=2));return 0
    except Exception as exc:
        print(json.dumps({"configured":False,"error_type":type(exc).__name__,"detail":"Check the private local credential file, permissions and provider setting; no values are printed."}));return 1

if __name__=="__main__":raise SystemExit(main())
