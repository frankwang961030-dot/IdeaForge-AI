"""Read a process secret or a Windows user-scoped credential. No plaintext files."""
import ctypes as ct
from ctypes import wintypes as wt
import os
import re

TARGET = "IdeaForgeAI/DeepSeek/Phase2"

class Credential(ct.Structure):
    _fields_ = [("Flags",wt.DWORD),("Type",wt.DWORD),("TargetName",wt.LPWSTR),
                ("Comment",wt.LPWSTR),("LastWritten",wt.FILETIME),
                ("CredentialBlobSize",wt.DWORD),("CredentialBlob",ct.c_void_p),
                ("Persist",wt.DWORD),("AttributeCount",wt.DWORD),("Attributes",ct.c_void_p),
                ("TargetAlias",wt.LPWSTR),("UserName",wt.LPWSTR)]

def read_key():
    if "DEEPSEEK_API_KEY" in os.environ:
        return os.environ["DEEPSEEK_API_KEY"].strip()
    if os.name != "nt" or os.getenv("IDEAFORGE_ALLOW_VAULT") != "1":
        return ""
    p=ct.POINTER(Credential)()
    vault=ct.WinDLL("Advapi32",use_last_error=True)
    if not vault.CredReadW(TARGET,1,0,ct.byref(p)):
        return ""
    try:
        return ct.string_at(p.contents.CredentialBlob,p.contents.CredentialBlobSize).decode("ascii",errors="ignore")
    finally:
        vault.CredFree(p)

def save_key(value):
    if not re.fullmatch(r"sk-[A-Za-z0-9_-]{20,160}",value):
        raise ValueError("Invalid format")
    blob=ct.create_string_buffer(value.encode("ascii"))
    c=Credential(Type=1, TargetName=TARGET, UserName="DeepSeek",
                 CredentialBlob=ct.addressof(blob),CredentialBlobSize=len(value),Persist=2)
    try:
        if not ct.WinDLL("Advapi32",use_last_error=True).CredWriteW(ct.byref(c),0):
            raise OSError("Windows Credential Manager unavailable")
    finally:
        ct.memset(ct.addressof(blob),0,len(blob))

if __name__=="__main__":
    import getpass
    import sys
    if not sys.stdin.isatty() or os.name!="nt":
        sys.exit("Use an interactive Windows console or set DEEPSEEK_API_KEY in the server environment.")
    print("IdeaForge AI  |  DeepSeek  |  Windows Credential Manager")
    print("Only enter a dedicated key. Blank cancels. Existing IdeaForge key will be replaced.")
    print("Save authorizes the local owner demo and one small synthetic validation call.")
    print("No model request is made by this setup script.")
    value=getpass.getpass("DeepSeek key (hidden): ").strip()
    if not value:
        sys.exit("Cancelled.")
    try:
        save_key(value)
        os.environ.pop("DEEPSEEK_API_KEY",None)
        os.environ["IDEAFORGE_ALLOW_VAULT"]="1"
        if read_key()!=value:
            raise ValueError()
    except (OSError,ValueError):
        sys.exit("Credential verification failed. Verify the format and Windows account.")
    print("Saved and verified. You may close this window.")

