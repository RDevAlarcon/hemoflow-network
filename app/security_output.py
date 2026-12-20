"""Redacción de diagnósticos y construcción explícita del entorno de procesos."""
import os
import re
from pathlib import Path
from urllib.parse import quote

from dotenv import dotenv_values
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

OS_KEYS=('PATH','Path','SYSTEMROOT','SystemRoot','WINDIR','COMSPEC','TEMP','TMP',
         'USERPROFILE','APPDATA','LOCALAPPDATA','HOMEDRIVE','HOMEPATH',
         'NUMBER_OF_PROCESSORS','PROCESSOR_ARCHITECTURE','PATHEXT')


def controlled_environment(values=None):
    result={key:os.environ[key] for key in OS_KEYS if key in os.environ}
    result.update({key:'2' for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS',
                                     'MKL_NUM_THREADS','NUMEXPR_NUM_THREADS')})
    result.update({key:str(value) for key,value in (values or {}).items() if value is not None})
    return result


def private_values():
    values=[]
    sources=[dict(os.environ)]
    for path in (Path('.env'),Path('.env.demo')):
        if not path.exists():
            continue
        sources.append(dotenv_values(path))
    for source in sources:
        for key,value in source.items():
            if not value:
                continue
            if any(part in key.upper() for part in ('PASSWORD','SECRET','TOKEN')):
                values.append(value)
            if key.endswith('_URL'):
                values.append(value)
                try:
                    password=make_url(value).password
                    if password:
                        values.append(password)
                except (ArgumentError,ValueError,TypeError):
                    pass
    return values


def redact(text,values=()):
    result=str(text)
    # Includes malformed/truncated URLs: authentication is never useful in diagnostics.
    result=re.sub(r"(?i)postgres(?:ql)?(?:\+[a-z0-9_]+)?://[^\s'\"<>]+",'[PRIVATE_DATABASE_URL]',result)
    result=re.sub(r"(?i)([a-z0-9_]*(?:password|passwd|secret|token)[a-z0-9_]*\s*[:=]\s*)(['\"])[^'\"\r\n]*\2",r'\1"[REDACTED]"',result)
    for value in sorted(set(values),key=len,reverse=True):
        for variant in (value,quote(value,safe='')):
            result=result.replace(variant,'[REDACTED]')
            if len(variant)>=8:
                result=re.sub(re.escape(variant[:8])+r"[^\s'\"<>,;\]\)]*",'[REDACTED]',result)
    return result
